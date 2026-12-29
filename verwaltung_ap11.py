#!/usr/bin/env python3
"""AP11 – Seiten der Personalverwaltung: Mitarbeiter, Arbeitszeitfreigaben, Arbeitszeitkonto, Urlaub und Abwesenheiten, Lohnvorbereitung,
Personalexport, Aufgabenstatistik – und die PIN-Zeiterfassung am Standortgerät.

Jede Adresse unter ``/admin/personal`` verlangt ihr eigenes Recht (``rechte_fuer``); das prüft die App vor jeder Seite, jedem Download und jeder
Aktion. Löhne sieht nur, wer zusätzlich ``loehne.sehen`` hat – die Arbeitszeitfreigabe allein genügt nie.
"""
import base64
import hashlib
import hmac
import html
import os
import re
import time
from datetime import date, datetime, timedelta

import lohnvorbereitung as lv
import personal as per
import zeiterfassung as zt
import sammelbearbeitung as sb

H = {}
PRAEFIX = "/admin/personal"
Fehler = per.Fehler

R_STAMM, R_ZEITEN, R_URLAUB, R_ABW, R_KONTEN, R_LOHN, R_EXPORT = ("personal.stammdaten", "personal.zeiten", "personal.urlaub", "personal.abwesenheit_details",
                                                                   "personal.konten", "personal.lohnvorbereitung", "personal.export")


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _w(form, name, standard=""):
    wert = form.get(name, standard)
    return str(wert if wert is not None and not hasattr(wert, "content") else standard).strip()


def _marke(text, art="grau"):
    farbe = {"gruen": "var(--st-ok-fg)", "rot": "var(--st-fehler-fg)", "honig": "var(--st-warn-fg)", "grau": "#555"}.get(art, "#555")
    return f'<span class="vw-marke {esc(art)}" style="color:{farbe};font-weight:600">{esc(text)}</span>'


def _datum(iso):
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return str(iso or "")


def _st(m):
    return per.stunden_text(m)


# ---------------------------------------------------------------- Rechte

# Adresse -> alle Rechte, die zusammen verlangt werden. Löhne: zusätzlich ``loehne.sehen`` (nur wo Beträge angezeigt werden).
SEITEN_RECHTE = {
    PRAEFIX: [R_STAMM], PRAEFIX + "/person": [R_STAMM], PRAEFIX + "/uebernahme": [R_STAMM],
    PRAEFIX + "/freigaben": [R_ZEITEN], PRAEFIX + "/zeit": [R_ZEITEN], PRAEFIX + "/zeiten": [R_ZEITEN], PRAEFIX + "/statistik": [R_ZEITEN],
    PRAEFIX + "/urlaub": [R_URLAUB], PRAEFIX + "/konto": [R_KONTEN], PRAEFIX + "/lohn": [R_LOHN], PRAEFIX + "/export": [R_EXPORT],
    PRAEFIX + "/export/datei": [R_EXPORT],
}
AKTIONEN_RECHTE = {
    PRAEFIX + "/aktion/person-speichern": [R_STAMM], PRAEFIX + "/aktion/person-neu": [R_STAMM], PRAEFIX + "/aktion/aktiv": [R_STAMM],
    PRAEFIX + "/aktion/verguetung": [R_STAMM, "loehne.sehen"], PRAEFIX + "/aktion/uebernahme": [R_STAMM, "loehne.sehen"],
    PRAEFIX + "/aktion/pin-setzen": [R_STAMM, "personal.verwalten"], PRAEFIX + "/aktion/pin-loeschen": [R_STAMM, "personal.verwalten"],
    PRAEFIX + "/aktion/bestaetigen": [R_ZEITEN], PRAEFIX + "/aktion/sammel": [R_ZEITEN], PRAEFIX + "/aktion/aendern": [R_ZEITEN], PRAEFIX + "/aktion/stornieren": [R_ZEITEN],
    PRAEFIX + "/aktion/zuruecknehmen": [R_ZEITEN], PRAEFIX + "/aktion/manuell": [R_ZEITEN],
    PRAEFIX + "/aktion/urlaub-festlegen": [R_URLAUB], PRAEFIX + "/aktion/urlaub-anpassen": [R_URLAUB], PRAEFIX + "/aktion/abw-neu": [R_URLAUB],
    PRAEFIX + "/aktion/abw-entscheiden": [R_URLAUB],
    PRAEFIX + "/aktion/konto-buchen": [R_KONTEN], PRAEFIX + "/aktion/konto-fest": [R_KONTEN],
    PRAEFIX + "/aktion/export-erstellen": [R_EXPORT],
}
# Alte Adressen der Zeiterfassung und Personen (werden auf die neuen Seiten umgeleitet; hier nur, damit auch sie ein Recht verlangen)
ALT_RECHTE = {"/admin/time": [R_ZEITEN], "/admin/time/create": [R_ZEITEN], "/admin/time/update": [R_ZEITEN], "/admin/time/delete": [R_ZEITEN], "/admin/time/export": [R_EXPORT],
              "/admin/employees": [R_STAMM], "/admin/task-report": [R_ZEITEN]}


def rechte_fuer(path):
    """Alle Rechte, die diese Adresse verlangt (leer = nicht Personalverwaltung)."""
    return list(SEITEN_RECHTE.get(path) or AKTIONEN_RECHTE.get(path) or ALT_RECHTE.get(path) or [])


def _reiter(h):
    alle = [("uebersicht", "Mitarbeiter", PRAEFIX, R_STAMM), ("freigaben", "Arbeitszeitfreigaben", PRAEFIX + "/freigaben", R_ZEITEN),
            ("zeiten", "Zeiten im Monat", PRAEFIX + "/zeiten", R_ZEITEN), ("urlaub", "Urlaub und Abwesenheiten", PRAEFIX + "/urlaub", R_URLAUB),
            ("konto", "Arbeitszeitkonto", PRAEFIX + "/konto", R_KONTEN), ("lohn", "Lohnvorbereitung", PRAEFIX + "/lohn", R_LOHN),
            ("export", "Personalexport", PRAEFIX + "/export", R_EXPORT), ("statistik", "Aufgabenstatistik", PRAEFIX + "/statistik", R_ZEITEN)]
    return [(k, n, href) for k, n, href, r in alle if h.darf(r)]


def _kopf(h, aktiv, unter=""):
    return H["admin_kopf"]("Personal", unter, "", reiter=_reiter(h), aktiv=aktiv)


def _meld(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _standort_name(sid):
    return (H.get("standort_name") or (lambda s: s))(sid)


def _standorte():
    return [(s["id"], s["name"]) for s in H["get_locations"]()]


def _monat(query):
    m = _p(query, "monat")
    return m if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m) else per.heute().strftime("%Y-%m")


def _monat_wahl(aktuell, ziel, extra=""):
    heute = per.heute()
    monate, j, m = [], heute.year, heute.month
    for _ in range(18):
        monate.append(f"{j:04d}-{m:02d}")
        m -= 1
        if m == 0:
            j, m = j - 1, 12
    if aktuell not in monate:
        monate.append(aktuell)
    opt = "".join(f'<option value="{esc(x)}"{" selected" if x == aktuell else ""}>{esc(x[5:])}/{esc(x[:4])}</option>' for x in sorted(monate, reverse=True))
    return (f'<form method="get" action="{esc(ziel)}" class="vw-inline-form"><label>Monat <select name="monat" onchange="this.form.submit()">{opt}</select></label>{extra}'
            '<noscript><button class="button" type="submit">Anzeigen</button></noscript></form>')


def _person_wahl(name, aktuell, leer="alle", nur_konto=False):
    opt = f'<option value="">{esc(leer)}</option>' if leer else ""
    for p in per.personen_liste():
        if nur_konto and not (p["stamm"] or {}).get("azk_aktiv"):
            continue
        opt += f'<option value="{esc(p["id"])}"{" selected" if p["id"] == aktuell else ""}>{esc(p["name"])}{"" if p["aktiv"] else " (inaktiv)"}</option>'
    return f'<select name="{esc(name)}">{opt}</select>'


def _optionen(paare, aktuell):
    return "".join(f'<option value="{esc(k)}"{" selected" if k == aktuell else ""}>{esc(n)}</option>' for k, n in paare)


def _tabelle(kopf, zeilen, leer="Keine Einträge.", attribute=()):
    """``attribute``: je Zeile das Auswahl-Attribut der Sammelbearbeitung (gleiche Reihenfolge wie ``zeilen``)."""
    if not zeilen:
        return f'<p class="vw-leer">{esc(leer)}</p>'
    return ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr>' + "".join(f"<th>{esc(k)}</th>" if not k.startswith("#") else f'<th class="zahl">{esc(k[1:])}</th>' for k in kopf) + "</tr>"
            + "".join(f"<tr{attribute[n] if attribute else ''}>" + "".join(f"<td>{z}</td>" if not str(kopf[i]).startswith("#") else f'<td class="zahl">{z}</td>' for i, z in enumerate(zeile)) + "</tr>" for n, zeile in enumerate(zeilen)) + "</table></div>")


def _hhmm(utc, work_date):
    if not utc:
        return ""
    lok = zt.lokal_von_utc(zt.utc_aus_text(utc))
    zusatz = f" (+{(lok.date() - date.fromisoformat(work_date)).days})" if lok.strftime("%Y-%m-%d") > work_date else ""
    return lok.strftime("%H:%M") + zusatz


def _form(aktion, inhalt, extra_klasse="", methode="post"):
    return f'<form method="{methode}" action="{PRAEFIX}/aktion/{esc(aktion)}" class="vw-formular {esc(extra_klasse)}">{inhalt}</form>'


def _hid(**werte):
    return "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in werte.items())


def _stunden_text_aus_eingabe(text):
    t = str(text or "").strip().replace(",", ".")
    if not t:
        return 0
    if ":" in t:
        h, _, m = t.partition(":")
        v = -1 if h.strip().startswith("-") else 1
        return v * (abs(int(h)) * 60 + int(m or 0))
    return int(round(float(t) * 60))


def _cent_aus_eingabe(text):
    t = str(text or "").strip().replace("€", "").replace(" ", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return int(round(float(t) * 100))
    except ValueError:
        raise Fehler("Bitte einen Betrag wie 14,50 eintragen.")


ART_NAMEN = dict(per.BESCHAEFTIGUNGSARTEN)
MODELL_NAMEN = dict(per.VERGUETUNGSMODELLE)


# ================================================================== Mitarbeiterübersicht

def seite_uebersicht(h, query):
    leute = per.personen_liste()
    z = lv.dashboard_zahlen()
    kennzahlen = (f'<section class="vw-karte"><h3>Heute zu tun</h3>'
                  f'<ul class="vw-liste"><li><a href="{PRAEFIX}/freigaben"><b>{z["offene_freigaben"]}</b> offene Arbeitszeitfreigaben</a></li>'
                  f'<li><b>{z["fehlende_enden"]}</b> fehlende Arbeitsenden</li><li><b>{z["auffaellig"]}</b> auffällige Zeitbuchungen</li>'
                  f'<li><a href="{PRAEFIX}/urlaub"><b>{z["urlaub_offen"]}</b> offene Urlaubs-/Abwesenheitsentscheidungen</a></li>'
                  f'<li><b>{z["abwesenheiten_bald"]}</b> Abwesenheiten in den nächsten 14 Tagen</li>'
                  f'<li><b>{z["lohnvorbereitung_unvollstaendig"]}</b> Mitarbeiter mit unvollständiger Lohnvorbereitung ({esc(z["lohnmonat"])})</li></ul></section>') if h.darf(R_ZEITEN) else ""
    zeilen = []
    ungeprueft = 0
    for p in leute:
        s = p["stamm"]
        if not s or not s["geprueft"]:
            ungeprueft += 1
        zeilen.append([f'<a href="{PRAEFIX}/person?id={esc(p["id"])}"><b>{esc(p["name"])}</b></a>', esc((s or {}).get("nummer", "–")),
                       esc(ART_NAMEN.get((s or {}).get("beschaeftigungsart", "unbestimmt"), "–")), esc(", ".join(_standort_name(x) for x in p["standorte"]) or "–"),
                       _marke("aktiv", "gruen") if p["aktiv"] else _marke("inaktiv", "grau"), "an" if (s or {}).get("azk_aktiv") else "aus",
                       "" if s and s["geprueft"] else _marke("prüfen", "honig")])
    uebernahme = ""
    if ungeprueft and h.darf(R_STAMM):
        uebernahme = (f'<div class="vw-meldung" role="status">{ungeprueft} Person(en) sind noch nicht geprüft (Beschäftigungsart, Wochenstunden, Arbeitstage). '
                      f'<a href="{PRAEFIX}/uebernahme">Übernahme der bisherigen Daten ansehen</a></div>')
    neu = _form("person-neu", '<label>Vorname *<input name="vorname" required></label><label>Nachname<input name="nachname"></label>'
                f'<label>Beschäftigungsart<select name="beschaeftigungsart">{"".join(f"<option value={k}>{esc(n)}</option>" for k, n in per.BESCHAEFTIGUNGSARTEN)}</select></label>'
                '<label>Eintritt<input type="date" name="eintritt"></label><button class="button primary">Person anlegen</button>')
    return (f'{_meld(query)}{_kopf(h, "uebersicht", "Alle Mitarbeiter dieses Unternehmens. Die PIN vergeben Sie unter Bestellungen → PIN.")}{uebernahme}'
            f'{kennzahlen}<section class="vw-karte"><h3>Mitarbeiter</h3>'
            + _tabelle(["Name", "Nr.", "Beschäftigung", "Standorte", "Status", "Arbeitszeitkonto", ""], zeilen, "Noch keine Mitarbeiter angelegt.", [sb.zeile("mitarbeiter", p["id"]) for p in leute]) + sb.leiste(h, "mitarbeiter")
            + f'</section><section class="vw-karte"><h3>Neue Person</h3>{neu}</section>')


# ================================================================== Stammdaten einer Person

def _pin_bereich(h, mid, p, query):
    """Bestell-PIN in der Personalakte: dieselbe PIN und dieselben Schutzregeln wie unter Bestellungen › PIN (keine zweite Datenhaltung)."""
    if not h.darf("personal.verwalten") or H.get("pins") is None:
        return ""
    bw = H["pins"]
    gesetzt = bw.pin_status().get(mid)
    lesbar = mid in bw.pins_lesbar()
    anzeige = ""
    if _p(query, "pin") == "anzeigen":
        pin, problem = bw.pin_lesen(mid)
        if problem:
            anzeige = f'<div class="vw-meldung fehler">{esc(problem)}</div>'
        else:
            H["sich"].protokollieren(H["wer"](h), "Bestellungen", mid, "Bestell-PIN eingesehen (Personalakte)", unternehmen_id=H["unternehmen"](), quelle="AP13")
            anzeige = (f'<div class="vw-schaetzung"><b>PIN von {esc(p["name"])}:</b> <span style="font-size:1.6em;letter-spacing:.15em;font-weight:700">{esc(pin)}</span>'
                       '<br><span class="vw-klein">Diese Ansicht wird im Protokoll festgehalten. Bitte nur der Person selbst nennen.</span></div>')
    if gesetzt:
        stand = _marke("PIN seit " + bw.tag_text(gesetzt), "gruen")
    else:
        stand = _marke("keine PIN", "grau")
    knoepfe = ""
    if lesbar:
        knoepfe = f'<p><a class="button" href="{PRAEFIX}/person?id={esc(mid)}&amp;pin=anzeigen">PIN anzeigen</a></p>'
    elif gesetzt:
        knoepfe = '<p class="vw-klein">Diese PIN ist älter als die Anzeige-Funktion. Einmal neu vergeben, dann lässt sie sich hier ansehen.</p>'
    neu = _form("pin-setzen", _hid(id=mid) + f'<label>{"Neue PIN" if gesetzt else "PIN"} ({bw.PIN_MIN} bis {bw.PIN_MAX} Ziffern)'
                f'<input name="pin" type="password" inputmode="numeric" pattern="[0-9]*" minlength="{bw.PIN_MIN}" maxlength="{bw.PIN_MAX}" autocomplete="new-password" required></label>'
                f'<button class="button primary">{"PIN ändern" if gesetzt else "PIN setzen"}</button>')
    loeschen = (_form("pin-loeschen", _hid(id=mid) + f'<button class="button danger" data-vw-confirm="PIN von {esc(p["name"])} löschen? Die Person kann dann nicht mehr bestellen oder stempeln.">PIN löschen</button>')
                if gesetzt else "")
    return (f'<section class="vw-karte"><h3>Bestell-PIN</h3><p>{stand}</p>{anzeige}{knoepfe}{neu}{loeschen}'
            '<p class="vw-klein">Mit dieser PIN bestellt die Person am Standort und stempelt am Zeitgerät. Die PIN wird verschlüsselt abgelegt, jede Ansicht, Änderung und Löschung steht im Protokoll. '
            'Es ist dieselbe PIN wie unter Bestellungen › PIN, nur an einer zweiten Stelle erreichbar.</p></section>')


def seite_person(h, query):
    mid = _p(query, "id")
    p = per.person_laden(mid)
    if not p:
        return f'{_kopf(h, "uebersicht")}<p class="vw-leer">Diese Person gibt es nicht.</p>'
    s = p["stamm"] or {}
    tage = {int(t) for t in str(s.get("arbeitstage") or "").split(",") if t}
    tage_html = "".join(f'<label class="vw-haken-zeile"><input type="checkbox" name="tag_{n}" value="1"{" checked" if n in tage else ""}> {esc(t)}</label>' for n, t in per.WOCHENTAGE)
    stand_html = "".join(f'<label class="vw-haken-zeile"><input type="checkbox" name="standort_{esc(i)}" value="1"{" checked" if i in p["standorte"] else ""}> {esc(n)}</label>' for i, n in _standorte())
    wochen = f'{(int(s.get("wochenstunden_min") or 0)) / 60:g}'.replace(".", ",") if s.get("wochenstunden_min") else ""
    form = _form("person-speichern", _hid(id=mid)
                 + f'<label>Vorname *<input name="vorname" value="{esc(s.get("vorname") or p["name"].split(" ")[0])}" required></label>'
                 f'<label>Nachname<input name="nachname" value="{esc(s.get("nachname") or " ".join(p["name"].split(" ")[1:]))}"></label>'
                 f'<label>Mitarbeiternummer<input name="nummer" value="{esc(s.get("nummer", ""))}" placeholder="wird vergeben"></label>'
                 f'<label>Beschäftigungsart<select name="beschaeftigungsart">{_optionen(per.BESCHAEFTIGUNGSARTEN, s.get("beschaeftigungsart", "unbestimmt"))}</select></label>'
                 f'<label>Vergütungsmodell<select name="verguetungsmodell">{_optionen(per.VERGUETUNGSMODELLE, s.get("verguetungsmodell", "offen"))}</select></label>'
                 f'<label>Eintritt<input type="date" name="eintritt" value="{esc(s.get("eintritt", ""))}"></label>'
                 f'<label>Austritt<input type="date" name="austritt" value="{esc(s.get("austritt", ""))}"></label>'
                 f'<label>Vertragliche Wochenarbeitszeit (Stunden)<input name="wochenstunden" value="{esc(wochen)}" inputmode="decimal" placeholder="z. B. 20 oder 12,5"></label>'
                 f'<fieldset class="vw-fest"><legend>Regelmäßige Arbeitstage (nur wenn vereinbart)</legend>{tage_html}'
                 f'<label>Grundlage bei unregelmäßigen Arbeitstagen<input name="arbeitstage_grund" value="{esc(s.get("arbeitstage_grund", ""))}" placeholder="z. B. laut Arbeitsvertrag §3"></label></fieldset>'
                 f'<fieldset class="vw-fest"><legend>Zugeordnete Standorte</legend>{stand_html}</fieldset>'
                 f'<fieldset class="vw-fest"><legend>Arbeitszeitkonto</legend><label class="vw-haken-zeile"><input type="checkbox" name="azk_aktiv" value="1"{" checked" if s.get("azk_aktiv") else ""}> Arbeitszeitkonto führen '
                 f'(bei Aushilfen standardmäßig aus)</label><label>Startmonat<input type="month" name="azk_start" value="{esc((s.get("azk_start") or "")[:7])}"></label></fieldset>'
                 '<button class="button primary">Stammdaten speichern</button>')
    aktiv = _form("aktiv", _hid(id=mid, aktiv="0" if p["aktiv"] else "1")
                  + ('<label>Austrittsdatum<input type="date" name="austritt"></label>' if p["aktiv"] else "")
                  + f'<button class="button">{"Deaktivieren (Verlauf bleibt erhalten)" if p["aktiv"] else "Wieder aktivieren"}</button>')
    verg = ""
    if h.darf("loehne.sehen"):
        verlauf = per.verguetung_verlauf(mid)
        zeilen = [[_datum(v["gueltig_ab"]) if v["gueltig_ab"] != per.UEBERNAHME_DATUM else "seit unbekannt", esc(MODELL_NAMEN.get(v["modell"], v["modell"])), esc(lv._satz_text(v)), esc(v["grund"]), esc(v["von"]), esc(v["am"][:16])] for v in reversed(verlauf)]
        verg = (f'<section class="vw-karte"><h3>Vergütung (vertraulich)</h3>' + _tabelle(["Gültig ab", "Modell", "Betrag", "Grund", "Von", "Eingetragen"], zeilen, "Noch keine Vergütung hinterlegt.")
                + _form("verguetung", _hid(id=mid) + '<label>Modell<select name="modell"><option value="stunde">Stundenlohn</option><option value="monat">Monatliches Festgehalt</option></select></label>'
                        '<label>Betrag (€) *<input name="betrag" inputmode="decimal" required placeholder="z. B. 14,50"></label><label>Gültig ab *<input type="date" name="gueltig_ab" required></label>'
                        '<label>Grund *<input name="grund" required placeholder="z. B. Lohnerhöhung"></label><button class="button primary">Neuen Satz eintragen</button>')
                + '<p class="vw-klein">Frühere Sätze bleiben erhalten und werden nie überschrieben. Beträge sind verschlüsselt gespeichert.</p></section>')
    jahr = per.heute().year
    uk = per.urlaub_konto(mid, jahr)
    info = (f'<section class="vw-karte"><h3>Urlaub {jahr}</h3><p>Anspruch {uk["anspruch"]:g} · Übertrag {uk["uebertrag"]:g} · genommen {uk["genommen"]:g} · geplant {uk["zukuenftig"]:g} · <b>Rest {uk["rest"]:g} Tage</b>'
            f'{"" if uk["bestaetigt"] else " (Anspruch noch nicht bestätigt)"}</p>' + (f'<p><a class="button" href="{PRAEFIX}/urlaub?jahr={jahr}">Urlaub verwalten</a></p>' if h.darf(R_URLAUB) else "") + "</section>")
    protokoll = [[esc(r["zeit"][:16]), esc(r["benutzer"]), esc(r["aktion"]), esc(r["nachher"]), esc(r["grund"])] for r in per.log_lesen(mid, 30) if h.darf("loehne.sehen") or not str(r["aktion"]).startswith("verguetung")]
    return (f'{_meld(query)}{_kopf(h, "uebersicht", esc(p["name"]) + " · Kennung " + esc(mid))}<section class="vw-karte"><h3>Stammdaten</h3>{form}'
            f'<p class="vw-klein">Die persönliche PIN gehört zur dauerhaften Kennung und bleibt bei Namensänderungen erhalten.</p>{aktiv}</section>{_pin_bereich(h, mid, p, query)}{verg}{info}'
            f'<section class="vw-karte"><h3>Änderungen an den Stammdaten</h3>' + _tabelle(["Zeit", "Von", "Aktion", "Neu", "Grund"], protokoll, "Noch keine Änderungen.") + "</section>")


# ================================================================== Übernahme

def seite_uebernahme(h, query):
    v = per.uebernahme_vorschau()
    zeilen = [[esc(z["name"]), "ja" if z["stamm_da"] else _marke("wird angelegt", "honig"), "ja" if z["pin"] else "nein", z["zeiten"], "–" if not z["lohn_in_einstellungen"] else ("wird verschlüsselt verschoben" if h.darf("loehne.sehen") else "vorhanden"),
               _marke("aktiv", "gruen") if z["aktiv"] else _marke("inaktiv", "grau")] for z in v["personen"]]
    knopf = ""
    if h.darf("loehne.sehen"):
        knopf = (_form("uebernahme", '<button class="button primary">Übernahme jetzt ausführen</button>')
                 + "<p class=\"vw-klein\">Die Übernahme ist beliebig oft wiederholbar. Es wird nichts gelöscht: Personen, PINs, Zeiten und Bestellungen bleiben unverändert. "
                   "Bisherige Stundenlöhne wandern aus den Einstellungen in den verschlüsselten Vergütungsverlauf (gültig „seit unbekannt“) und werden erst danach aus den Einstellungen entfernt.</p>")
    else:
        knopf = '<p class="vw-klein">Die Übernahme der Vergütungsdaten dürfen nur Benutzer mit dem Recht „Löhne und Gehälter sehen“ ausführen.</p>'
    return (f'{_meld(query)}{_kopf(h, "uebersicht", "Kontrollierte Übernahme der bisherigen Mitarbeiterdaten – erst Vorschau, dann Ausführung.")}'
            f'<section class="vw-karte"><h3>Vorschau</h3><p>{v["gesamt"]} Person(en), davon {v["neu"]} ohne Stammdaten und {v["lohn_zu_verschieben"] if h.darf("loehne.sehen") else "–"} mit Stundenlohn in den Einstellungen.</p>'
            + _tabelle(["Name", "Stammdaten", "PIN", "Zeiten", "Stundenlohn", "Status"], zeilen) + knopf + "</section>")


# ================================================================== Arbeitszeitfreigaben

def _af_text(af):
    return "<br>".join(f'<span style="color:var(--st-fehler-fg)">{esc(t)}</span>' for _k, t in af) or _marke("in Ordnung", "gruen")


def seite_freigaben(h, query):
    gruppen = zt.offene_zeiten(bis_datum=per.heute())
    standort = _p(query, "standort")
    if standort:
        gruppen = {k: v for k, v in gruppen.items() if k[1] == standort}
    html_gr = ""
    nach_datum = {}
    for (d, ort), liste in gruppen.items():
        nach_datum.setdefault(d, []).append((ort, liste))
    for d in sorted(nach_datum, reverse=True):
        html_gr += f'<h3>{esc(_datum(d))}</h3>'
        for ort, liste in sorted(nach_datum[d]):
            zeilen, summe, unvoll, ok_felder = [], 0, 0, ""
            for e in liste:
                z = e["z"]
                pausen = ", ".join(f"{a}–{b}" for a, b in e["pausen"]) or "–"
                if z["ende_utc"]:
                    summe += int(z["netto_min"] or 0)
                else:
                    unvoll += 1
                status = _marke("bestätigungsreif", "gruen") if e["ok"] else _marke("prüfen", "honig")
                trotz = "" if not z["ende_utc"] or e["ok"] else '<label class="vw-haken-zeile"><input type="checkbox" name="trotz" value="1"> trotzdem bestätigen</label>'
                aktion = (f'<form method="post" action="{PRAEFIX}/aktion/bestaetigen" class="vw-inline-form">{_hid(id=z["id"], version=z["version"], zurueck=query_zurueck(query))}{trotz}'
                          f'<button class="button primary"{" disabled" if not z["ende_utc"] else ""}>Bestätigen</button></form> <a class="button" href="{PRAEFIX}/zeit?id={z["id"]}">Bearbeiten</a>')
                if e["ok"]:
                    ok_felder += f'<input type="hidden" name="p_{z["id"]}" value="{z["version"]}">'
                zeilen.append([f'<b>{esc(z["employee_name"])}</b>', esc(z["start_time"]), esc(_hhmm(z["ende_utc"], z["work_date"]) or "fehlt"), esc(pausen),
                               _st(z["netto_min"]) if z["ende_utc"] else "–", esc(z["note"] or ""), _af_text(e["auffaellig"]), status, aktion])
            fuss = (f'<p><b>Gesamt {esc(_standort_name(ort) if ort in dict(_standorte()) else ort)}: {_st(summe)}</b>'
                    + (f' · {unvoll} Zeit(en) ohne Ende nicht eingerechnet' if unvoll else "") + "</p>")
            sammel = ""
            if ok_felder:
                sammel = (f'<form method="post" action="{PRAEFIX}/aktion/sammel">{_hid(zurueck=query_zurueck(query))}{ok_felder}'
                          '<button class="button primary">Alle vollständigen und unauffälligen bestätigen</button> <span class="vw-klein">Auffällige und unvollständige Zeiten bleiben offen.</span></form>')
            html_gr += (f'<section class="vw-karte"><h4>{esc(ort)}</h4>'
                        + _tabelle(["Name", "Beginn", "Ende", "Pausen", "#Netto", "Bemerkung", "Auffälligkeiten", "Status", ""], zeilen, attribute=[sb.zeile("arbeitszeiten", e["z"]["id"], e["z"]["version"]) for e in liste]) + fuss + sammel + "</section>")
    orte = "".join(f'<option value="{esc(i)}"{" selected" if i == standort else ""}>{esc(n)}</option>' for i, n in _standorte())
    filt = f'<form method="get" action="{PRAEFIX}/freigaben" class="vw-inline-form"><label>Standort <select name="standort" onchange="this.form.submit()"><option value="">alle</option>{orte}</select></label></form>'
    gesamt = sum(len(v) for v in gruppen.values())
    return (f'{_meld(query)}{_kopf(h, "freigaben", "Offene Arbeitszeiten nach Datum und Standort. Vergangene Tage bleiben sichtbar, bis sie bearbeitet sind.")}{filt}'
            + (html_gr or '<p class="vw-leer">Keine offenen Arbeitszeiten – alles bearbeitet.</p>') + f'<p class="vw-klein">{gesamt} offene Arbeitszeit(en). Es wird nie automatisch korrigiert, gekürzt oder ein Pausenabzug vorgenommen.</p>' + sb.leiste(h, "arbeitszeiten"))


def query_zurueck(query):
    s = _p(query, "standort")
    return PRAEFIX + "/freigaben" + (f"?standort={s}" if s else "")


# ================================================================== Eine Arbeitszeit ansehen und bearbeiten

def seite_zeit(h, query):
    e = zt.eintrag(_p(query, "id") or 0)
    if not e:
        return f'{_kopf(h, "freigaben")}<p class="vw-leer">Diese Arbeitszeit gibt es nicht.</p>'
    z = e["z"]
    lok = lambda t: zt.lokal_text(zt.utc_aus_text(t)) if t else ""
    pausen_felder = ""
    aktive = [p for p in e["pausen"] if p["aktiv"]]
    for i in range(max(len(aktive), 0) + 2):
        pb = lok(aktive[i]["beginn_utc"]) if i < len(aktive) else ""
        pe = lok(aktive[i]["ende_utc"]) if i < len(aktive) else ""
        pausen_felder += (f'<label>Pause {i + 1} von<input name="pb_{i}" value="{esc(pb)}" placeholder="JJJJ-MM-TT HH:MM"></label>'
                          f'<label>bis<input name="pe_{i}" value="{esc(pe)}" placeholder="JJJJ-MM-TT HH:MM"></label>')
    form = _form("aendern", _hid(id=z["id"], version=z["version"])
                 + f'<label>Beginn *<input name="beginn" value="{esc(lok(z["beginn_utc"]))}" required placeholder="JJJJ-MM-TT HH:MM"></label>'
                 f'<label>Ende<input name="ende" value="{esc(lok(z["ende_utc"]))}" placeholder="JJJJ-MM-TT HH:MM"></label>{pausen_felder}'
                 f'<label>Bemerkung<input name="bemerkung" value="{esc(z["note"] or "")}"></label>'
                 f'<label>Begründung der Änderung *<input name="grund" required placeholder="z. B. Ende vergessen, laut Rücksprache 17:30"></label>'
                 + '<button class="button primary">Änderung speichern</button>')
    if z["freigabe"] == "bestaetigt":
        form = '<p class="vw-klein">Diese Zeit ist bestätigt. Eine Änderung macht sie wieder offen und verlangt eine neue Freigabe.</p>' + form
    knoepfe = ""
    if z["freigabe"] == "offen" and z["ende_utc"]:
        knoepfe += _form("bestaetigen", _hid(id=z["id"], version=z["version"], zurueck=PRAEFIX + "/freigaben") + ('<label class="vw-haken-zeile"><input type="checkbox" name="trotz" value="1"> trotz Auffälligkeit bestätigen</label>' if e["auffaellig"] else "")
                         + '<button class="button primary">Bestätigen</button>')
    if z["freigabe"] == "bestaetigt":
        knoepfe += _form("zuruecknehmen", _hid(id=z["id"], version=z["version"]) + '<label>Grund *<input name="grund" required></label><button class="button">Freigabe zurücknehmen</button>')
    if z["freigabe"] != "storniert":
        knoepfe += _form("stornieren", _hid(id=z["id"], version=z["version"]) + '<label>Grund *<input name="grund" required></label><button class="button">Stornieren (nicht löschen)</button>')

    def j(t):
        try:
            import json
            d = json.loads(t or "{}")
        except ValueError:
            return esc(t)
        if not d:
            return "–"
        pa = "; ".join(f"{a[11:]}–{b[11:] if b else 'offen'}" for a, b in d.get("pausen", [])) or "keine"
        return esc(f'{d.get("beginn", "")[5:]} bis {d.get("ende", "")[5:] or "offen"}, Pausen: {pa}, Netto {_st(d.get("netto_min")) if d.get("netto_min") is not None else "–"}, {d.get("freigabe", "")}')
    verlauf = [[esc(r["zeit"][:16]), esc(r["benutzer"]), esc(r["art"]), j(r["vorher"]), j(r["nachher"]), esc(_st(r["netto_vorher"]) if r["netto_vorher"] is not None else "–"),
                esc(_st(r["netto_nachher"]) if r["netto_nachher"] is not None else "–"), esc(r["grund"])] for r in e["verlauf"]]
    roh = [[esc(r["zeit_utc"].replace("T", " ")), esc(zt.ARTEN.get(r["art"], r["art"])), esc(r["standort"]), esc(r["quelle"])] for r in e["roh"]]
    kopf = (f'<section class="vw-karte"><h3>{esc(z["employee_name"])} · {esc(_datum(z["work_date"]))} · {esc(z["work_location"])}</h3>'
            f'<p>Netto {_st(z["netto_min"]) if z["ende_utc"] else "–"} · Pause {z["pause_min"]} Min. · Status {esc(z["freigabe"])}'
            f'{" · bestätigt von " + esc(z["freigabe_von"]) if z["freigabe"] == "bestaetigt" else ""}</p><p>{_af_text(e["auffaellig"])}</p></section>')
    return (f'{_meld(query)}{_kopf(h, "freigaben")}{kopf}<section class="vw-karte"><h3>Bearbeiten</h3>{form}{knoepfe}</section>'
            f'<section class="vw-karte"><h3>Änderungsverlauf</h3>' + _tabelle(["Zeit", "Benutzer", "Art", "Vorher", "Nachher", "Netto vorher", "Netto nachher", "Begründung"], verlauf, "Keine Änderungen.")
            + '</section><section class="vw-karte"><h3>Ursprüngliche Buchungen am Gerät (unveränderlich)</h3>' + _tabelle(["Zeit (UTC)", "Buchung", "Standort", "Quelle"], roh, "Keine Gerätebuchungen (nachgetragen oder aus dem Altbestand).") + "</section>")


# ================================================================== Monatsliste, Nachtrag

def seite_zeiten(h, query):
    monat = _monat(query)
    mid = _p(query, "person")
    eint = zt.eintraege_monat(monat, mid=mid)
    zeilen = []
    for z in eint:
        marke = {"bestaetigt": _marke("bestätigt", "gruen"), "offen": _marke("offen", "honig")}.get(z["freigabe"], esc(z["freigabe"]))
        zeilen.append([esc(_datum(z["work_date"])), esc(z["employee_name"]), esc(z["work_location"]), esc(z["start_time"]), esc(_hhmm(z["ende_utc"], z["work_date"]) or z["end_time"] or "fehlt"),
                       z["pause_min"], _st(z["netto_min"]) if z["netto_min"] is not None else "–", marke, f'<a href="{PRAEFIX}/zeit?id={z["id"]}">Ansehen</a>'])
    orte = "".join(f'<option value="{esc(n)}">{esc(n)}</option>' for _i, n in _standorte())
    nachtrag = _form("manuell", f'<label>Person *{_person_wahl("id", "", "bitte wählen")}</label><label>Standort *<select name="standort">{orte}</select></label>'
                     '<label>Beginn *<input name="beginn" required placeholder="JJJJ-MM-TT HH:MM"></label><label>Ende *<input name="ende" required placeholder="JJJJ-MM-TT HH:MM"></label>'
                     '<label>Pause von<input name="pb" placeholder="JJJJ-MM-TT HH:MM"></label><label>Pause bis<input name="pe" placeholder="JJJJ-MM-TT HH:MM"></label>'
                     '<label>Begründung *<input name="grund" required placeholder="z. B. Buchung am Gerät vergessen"></label><button class="button primary">Zeit nachtragen</button>')
    gesamt = sum(int(z["netto_min"] or 0) for z in eint if z["freigabe"] == "bestaetigt" and z["ende_utc"])
    return (f'{_meld(query)}{_kopf(h, "zeiten", "Alle Arbeitszeiten eines Monats.")}<div class="vw-knopfreihe">{_monat_wahl(monat, PRAEFIX + "/zeiten")}'
            f'<form method="get" action="{PRAEFIX}/zeiten" class="vw-inline-form"><input type="hidden" name="monat" value="{esc(monat)}"><label>Person {_person_wahl("person", mid)}</label><button class="button">Filtern</button></form></div>'
            + f'<section class="vw-karte"><h3>Zeiten {esc(monat[5:])}/{esc(monat[:4])} · bestätigt gesamt {_st(gesamt)}</h3>'
            + _tabelle(["Datum", "Name", "Standort", "Beginn", "Ende", "#Pause (Min.)", "#Netto", "Status", ""], zeilen, "Keine Zeiten in diesem Monat.")
            + f'</section><section class="vw-karte"><h3>Zeit nachtragen</h3>{nachtrag}<p class="vw-klein">Nachträge sind offen und müssen bestätigt werden. Beginn und Ende kommen von Ihnen – es wird nichts erfunden.</p></section>')


# ================================================================== Urlaub und Abwesenheiten

def seite_urlaub(h, query):
    try:
        jahr = int(_p(query, "jahr") or per.heute().year)
    except ValueError:
        jahr = per.heute().year
    zeilen, felder = [], ""
    for p in per.personen_liste(nur_aktive=True):
        uk = per.urlaub_konto(p["id"], jahr)
        s = p["stamm"] or {}
        vorschlag = per.urlaub_anteilig_vorschlag(p["id"], jahr, uk["anspruch"]) if uk["anspruch"] and (s.get("eintritt", "")[:4] == str(jahr) or s.get("austritt", "")[:4] == str(jahr)) else None
        zeilen.append([f'<a href="{PRAEFIX}/person?id={esc(p["id"])}"><b>{esc(p["name"])}</b></a>', f'{uk["anspruch"]:g}', f'{uk["uebertrag"]:g}', f'{uk["anpassung"]:+g}', f'{uk["genommen"]:g}', f'{uk["zukuenftig"]:g}',
                       f'<b>{uk["rest"]:g}</b>', "ja" if uk["bestaetigt"] else _marke("nicht bestätigt", "honig"),
                       (f'Vorschlag bei Ein-/Austritt: {vorschlag["tage"]:g} Tage ({vorschlag["monate"]} volle Monate) – nur ein Vorschlag, nicht gebucht' if vorschlag else "")
                       + (f' · {uk["unklar"]} Urlaub mit unklarer Tagezahl' if uk["unklar"] else "")])
    fest = _form("urlaub-festlegen", f'<input type="hidden" name="jahr" value="{jahr}"><label>Person *{_person_wahl("id", "", "bitte wählen")}</label><label>Jahresanspruch (Tage) *<input name="anspruch" inputmode="decimal" required></label>'
                 '<label>Übertrag aus dem Vorjahr (Tage)<input name="uebertrag" inputmode="decimal" value="0"></label><label>Notiz / Grundlage<input name="notiz" placeholder="z. B. laut Arbeitsvertrag"></label>'
                 '<button class="button primary">Anspruch festlegen und bestätigen</button>')
    anp = _form("urlaub-anpassen", f'<input type="hidden" name="jahr" value="{jahr}"><label>Person *{_person_wahl("id", "", "bitte wählen")}</label><label>Tage (+/−) *<input name="tage" inputmode="decimal" required></label>'
                '<label>Begründung *<input name="grund" required></label><button class="button">Anpassung eintragen</button>')
    arten = [(k, n) for k, n in per.ABWESENHEITSARTEN if k != "krank" or h.darf(R_ABW)]
    neu = _form("abw-neu", f'<label>Person *{_person_wahl("id", "", "bitte wählen")}</label><label>Art *<select name="art">{"".join(f"<option value={k}>{esc(n)}</option>" for k, n in arten)}</select></label>'
                '<label>Von *<input type="date" name="von" required></label><label>Bis *<input type="date" name="bis" required></label>'
                '<label>Stunden je Tag (optional)<input name="stunden" inputmode="decimal" placeholder="nur wenn abweichend"></label>'
                '<label>Tage von Hand (nur bei unregelmäßigen Arbeitstagen)<input name="tage_manuell" inputmode="decimal"></label><label>Begründung dafür<input name="tage_grund"></label>'
                '<label>Notiz (keine medizinischen Angaben)<input name="notiz"></label><label class="vw-haken-zeile"><input type="checkbox" name="sofort" value="1"> gleich genehmigen</label>'
                '<button class="button primary">Abwesenheit eintragen</button>')
    abw_zeilen, abw_wahl = [], []
    namen = {p["id"]: p["name"] for p in per.personen_liste()}
    for a in per.abwesenheiten("", date(jahr, 1, 1), date(jahr, 12, 31)):
        if a["art"] == "krank" and not h.darf(R_ABW):
            continue
        tage = per._abw_tage(a, per.person_laden(a["mitarbeiter_id"])["stamm"] if per.person_laden(a["mitarbeiter_id"]) else {})
        entsch = ""
        if a["status"] == "beantragt":
            entsch = (f'<form method="post" action="{PRAEFIX}/aktion/abw-entscheiden" class="vw-inline-form">{_hid(aid=a["id"])}<button class="button primary" name="entscheidung" value="genehmigt">Genehmigen</button> '
                      f'<button class="button" name="entscheidung" value="abgelehnt">Ablehnen</button></form>')
        elif a["status"] == "genehmigt":
            entsch = (f'<form method="post" action="{PRAEFIX}/aktion/abw-entscheiden" class="vw-inline-form">{_hid(aid=a["id"])}<input name="grund" placeholder="Grund *" required>'
                      f'<button class="button" name="entscheidung" value="storniert">Zurücknehmen</button></form>')
        abw_wahl.append(sb.zeile("abwesenheiten", a["id"]) if entsch else "")
        abw_zeilen.append([esc(namen.get(a["mitarbeiter_id"], a["mitarbeiter_id"])), esc(dict(per.ABWESENHEITSARTEN)[a["art"]]), esc(_datum(a["von"])), esc(_datum(a["bis"])),
                           "unklar" if tage is None else f"{tage:g}", esc(a["status"]), esc(a["notiz"]), entsch])
    return (f'{_meld(query)}{_kopf(h, "urlaub", "Urlaubsansprüche, Urlaub und weitere Abwesenheiten. Es verfällt oder verschwindet nichts automatisch.")}'
            f'<div class="vw-knopfreihe"><a class="button" href="{PRAEFIX}/urlaub?jahr={jahr - 1}">‹ {jahr - 1}</a> <b>{jahr}</b> <a class="button" href="{PRAEFIX}/urlaub?jahr={jahr + 1}">{jahr + 1} ›</a></div>'
            f'<section class="vw-karte"><h3>Urlaub {jahr}</h3>' + _tabelle(["Name", "#Anspruch", "#Übertrag", "#Anpassung", "#Genommen", "#Geplant", "#Rest", "Bestätigt", "Hinweis"], zeilen, "Keine Mitarbeiter.")
            + f'<p class="vw-klein">Tage werden nur aus den vereinbarten Arbeitstagen der Person gezählt – nie pauschal als Fünf-Tage-Woche. Gesetzliche Feiertage werden nicht automatisch abgezogen. Krankheit mindert den Urlaub nicht.</p></section>'
            f'<section class="vw-karte"><h3>Abwesenheiten {jahr}</h3>' + _tabelle(["Name", "Art", "Von", "Bis", "#Tage", "Status", "Notiz", ""], abw_zeilen, "Keine Abwesenheiten.", abw_wahl) + sb.leiste(h, "abwesenheiten") + "</section>"
            f'<section class="vw-karte"><h3>Neue Abwesenheit</h3>{neu}</section><section class="vw-karte"><h3>Jahresanspruch festlegen</h3>{fest}</section><section class="vw-karte"><h3>Individuelle Anpassung</h3>{anp}</section>')


# ================================================================== Arbeitszeitkonto

def seite_konto(h, query):
    monat = _monat(query)
    mid = _p(query, "person")
    leute = [p for p in per.personen_liste() if (p["stamm"] or {}).get("azk_aktiv")]
    if not mid and leute:
        mid = leute[0]["id"]
    kopf = (f'<div class="vw-knopfreihe">{_monat_wahl(monat, PRAEFIX + "/konto", f"<input type=hidden name=person value={esc(mid)}>")}'
            f'<form method="get" action="{PRAEFIX}/konto" class="vw-inline-form"><input type="hidden" name="monat" value="{esc(monat)}"><label>Person {_person_wahl("person", mid, "", True)}</label><button class="button">Anzeigen</button></form></div>')
    ohne = [p["name"] for p in per.personen_liste(nur_aktive=True) if not (p["stamm"] or {}).get("azk_aktiv")]
    if not mid:
        return (f'{_meld(query)}{_kopf(h, "konto")}<p class="vw-leer">Für niemanden ist ein Arbeitszeitkonto aktiviert (bei Aushilfen standardmäßig aus).</p>'
                f'<p class="vw-klein">Ohne Konto werden nur die tatsächlich geleisteten, bestätigten Stunden je Monat erfasst – ohne Sollstunden und ohne Minusstunden.</p>')
    k = lv.konto(mid, monat)
    p = per.person_laden(mid)
    if "saldo" not in k:
        inhalt = f'<p>{esc(" ".join(k["hinweise"]))}</p>'
    else:
        pf = lambda m: "nicht berechenbar" if m is None else _st(m)
        sv = lambda m, z=True: "nicht berechenbar" if m is None else per.stunden_text(m, z)
        zeilen_k = [["Vertragliche Sollarbeitszeit des ganzen Monats", pf(k["soll_monat"])],
                    ["Bis gestern angefallene Sollarbeitszeit", pf(k["soll_bis_heute"])],
                    ["− Sollminderung (Feiertag, Arbeitsausfall)", pf(-k["soll_minderung"]) if k["soll_minderung"] else "0:00 Std."],
                    ["Tatsächlich geleistet – bestätigt", pf(k["ist_bestaetigt"])],
                    ["Tatsächlich geleistet – noch nicht bestätigt", pf(k["ist_unbestaetigt"])],
                    ["Angerechnete Abwesenheit (bis gestern, Urlaub/Krankheit)", pf(k["angerechnet"])],
                    ["Geplante zukünftige Abwesenheit (noch nicht angerechnet)", pf(k["abwesenheit_geplant"])],
                    ["Gutschriften / Abzüge", f'{pf(k["gutschrift"])} / {pf(-k["abzug"]) if k["abzug"] else "0:00 Std."}'],
                    ["davon Überstundenabbau (nicht angerechnet)", pf(k["abbau"])],
                    ["<b>Vorläufige Abweichung</b> (rechnerisch, Soll nur bis gestern)", f'<b>{sv(k["saldo_vorlaeufig"])}</b>'],
                    ["<b>Bestätigter Saldo</b> (nur nach Monatsende, Freigabe, Klärung)", f'<b>{sv(k["saldo_bestaetigt"]) if k["saldo_bestaetigt"] is not None else "noch nicht bestätigt"}</b>'],
                    ["Übertrag aus dem Vormonat" + ("" if k.get("uebertrag_sicher") else " (vorläufig)"), per.stunden_text(k["uebertrag"], True)],
                    ["<b>Kumulierter Saldo</b> " + ("(bestätigt)" if k.get("kumuliert_bestaetigt") is not None else "(vorläufig)"),
                     f'<b>{sv(k["kumuliert_bestaetigt"] if k.get("kumuliert_bestaetigt") is not None else k["kumuliert"])}</b>']]
        if k.get("uebertrag_kette"):
            zeilen_k.append(["Herkunft des Übertrags", esc("; ".join(f'{e["monat"]}: {per.stunden_text(e["saldo"], True) if e["saldo"] is not None else "unklar"}{"" if e["fest"] else " (nicht festgeschrieben)"}' for e in k["uebertrag_kette"]))])
        status = (_marke("VORLÄUFIG", "rot") + " " + esc(" ".join(k["vorlaeufig_gruende"]))) if k["vorlaeufig"] else _marke("bestätigt – festschreibbar", "gruen")
        minus_feld = ('<label class="vw-haken-zeile"><input type="checkbox" name="minus_geprueft" value="1"> Die Minusstunden wurden geprüft (Arbeitseinteilung, Betriebsausfall, Klärung)</label>'
                      '<label>Begründung<input name="grund"></label>') if k.get("minus_pruefen") else ""
        inhalt = (f'<p>{status}</p>' + _tabelle(["Posten", "#Wert"], zeilen_k)
                  + "".join(f'<p style="color:var(--st-warn-fg)">{esc(t)}</p>' for t in k["hinweise"])
                  + (f'<p>{_marke("festgeschrieben von " + k["fest"]["festgeschrieben_von"] + " am " + k["fest"]["festgeschrieben_am"][:16], "gruen")}</p>' if k.get("fest") else
                     (_form("konto-fest", _hid(id=mid, monat=monat) + minus_feld + '<button class="button primary">Monat festschreiben</button>') if not k["vorlaeufig"] else
                      '<p class="vw-klein">Festschreiben ist erst möglich, wenn der Monat zu Ende ist, alle Zeiten freigegeben und alle Sachverhalte geklärt sind.</p>')))
        buch = [[esc(b["monat"]), esc(dict(lv.KONTO_ARTEN)[b["art"]]), _st(b["minuten"]), esc(b["grund"]), esc(b["benutzer"]), esc(b["zeit"][:16])] for b in lv.konto_buchungen(mid)]
        inhalt += ('<h4>Buchungen</h4>' + _tabelle(["Monat", "Art", "Dauer", "Grund", "Von", "Zeit"], buch, "Keine Buchungen.")
                   + _form("konto-buchen", _hid(id=mid, monat=monat) + f'<label>Art<select name="art">{"".join(f"<option value={a}>{esc(n)}</option>" for a, n in lv.KONTO_ARTEN)}</select></label>'
                           '<label>Dauer (Std.:Min.) *<input name="dauer" required placeholder="z. B. 8:00"></label><label>Grund *<input name="grund" required></label><button class="button">Buchen</button>'))
    return (f'{_meld(query)}{_kopf(h, "konto", "Soll, Ist, Abwesenheiten und Saldo – nachvollziehbar aus der Arbeitszeitvereinbarung.")}{kopf}'
            f'<section class="vw-karte"><h3>{esc(p["name"]) if p else ""} · {esc(monat[5:])}/{esc(monat[:4])}</h3>{inhalt}</section>'
            + (f'<p class="vw-klein">Ohne Arbeitszeitkonto (nur tatsächliche Zeiten, keine Minusstunden): {esc(", ".join(ohne))}.</p>' if ohne else "")
            + '<p class="vw-klein">Minusstunden entstehen nie pauschal aus fehlender Arbeitseinteilung oder Arbeitsausfall durch den Betrieb – solche Fälle werden zur Prüfung angezeigt und per Sollminderung gebucht. '
              'Ein Wechsel des Kontomodells verändert festgeschriebene Salden nicht.</p>')


# ================================================================== Lohnvorbereitung

def seite_lohn(h, query):
    monat = _monat(query)
    wage = h.darf("loehne.sehen")
    d = lv.vorbereitung(monat, wage)
    zeilen = []
    for z in d["zeilen"]:
        a = z["abwesenheit"]
        ab = lambda art: (f'{a[art]["tage"]:g} Tg.' + (" ⚠" if a[art]["unklar"] else "")) if art in a else "–"
        k = z["konto"]
        r = [f'<b>{esc(z["name"])}</b>', esc(ART_NAMEN.get(z["art"], z["art"])) + "<br><small>" + esc(MODELL_NAMEN.get(z["modell"], z["modell"])) + "</small>"]
        if wage:
            r.append(esc(z["gueltiger_satz"]))
        r += [_st(z["minuten"]), ab("urlaub"), ab("krank"), _st(a["ueberstunden"]["min"]) if "ueberstunden" in a else "–", ab("unbezahlt"), f'{z["offen"]} / {z["unvollstaendig"]}',
              ((per.stunden_text(k["saldo_bestaetigt"], True) if k.get("saldo_bestaetigt") is not None else "vorläufig " + (per.stunden_text(k["saldo_vorlaeufig"], True) if k.get("saldo_vorlaeufig") is not None else "unklar")) if k else "–")]
        if wage:
            seg = "<br>".join(f'{_st(g["min"])} × {per.euro(g["satz"])} = {per.euro(g["betrag"])}' if g["modell"] == "stunde" and g["satz"] else f'{_st(g["min"])} (Festgehalt/kein Satz)' for g in z["segmente"]) or "–"
            r += [seg, (per.euro(z["betrag_abwesenheit"]) if z["betrag_abwesenheit"] is not None else "–") + (f'<br><small>geplant, nicht enthalten: {per.euro(z["betrag_abwesenheit_geplant"])}</small>' if z.get("betrag_abwesenheit_geplant") else ""), per.euro(z["festgehalt"]) if z["festgehalt"] is not None else "–",
                  f'<b>{per.euro(z["betrag_gesamt"])}</b>' if z["betrag_gesamt"] is not None else "–"]
        r += [(_marke("vollständig", "gruen") if z["vollstaendig"] else _marke("prüfen", "rot")) + "".join(f"<br><small>{esc(t)}</small>" for t in z["hinweise"])]
        zeilen.append(r)
    kopf = ["Name", "Beschäftigung / Modell"] + (["Gültiger Satz"] if wage else []) + ["#Bestätigte Stunden", "Urlaub", "Krank", "ÜStd.-Abbau", "Unbezahlt", "Offen / unvollst.", "Kontosaldo (bestätigt / vorläufig)"]
    if wage:
        kopf += ["Bestätigte Arbeitsvergütung", "#Angefallene Abwesenheit", "#Festgehalt", "#Summe vorläufig (ohne geplante Abwesenheit)"]
    kopf += ["Stand"]
    veraltet = lv.stand_veraltet(monat, wage) if h.darf(R_EXPORT) else None
    meldung = (f'<div class="vw-meldung fehler" role="alert">{esc(d["hinweis"])}</div>' if d["hinweis"] else '<div class="vw-meldung" role="status">Alle Zeiten sind freigegeben und der Monat ist beendet.</div>')
    if veraltet:
        meldung += '<div class="vw-meldung fehler" role="alert">Seit dem letzten Export haben sich Daten dieses Monats geändert. Bitte einen neuen Exportstand erstellen.</div>'
    hinweis = ('<p class="vw-klein">Das ist eine <b>Vorbereitung</b> für die Lohnabrechnung durch den Steuerberater, keine Lohnabrechnung. Es werden keine Lohnsteuer, keine Sozialversicherungsbeiträge, '
               'kein Nettolohn und keine Zuschläge (Sonn-/Feiertag, Nacht) berechnet. Annahmen: siehe docs/AP11_BERECHNUNGSANNAHMEN.md.'
               + ("" if wage else " Beträge und Sätze sehen nur Benutzer mit dem Recht „Löhne und Gehälter sehen“.") + "</p>")
    return (f'{_meld(query)}{_kopf(h, "lohn", "Monatsübersicht zur Vorbereitung der Lohnabrechnung.")}<div class="vw-knopfreihe">{_monat_wahl(monat, PRAEFIX + "/lohn")}'
            + (f'<a class="button primary" href="{PRAEFIX}/export?monat={esc(monat)}">Export für den Steuerberater</a>' if h.darf(R_EXPORT) else "") + f'</div>{meldung}'
            + f'<section class="vw-karte"><h3>{esc(monat[5:])}/{esc(monat[:4])}</h3>' + _tabelle(kopf, zeilen, "Für diesen Monat gibt es keine Mitarbeiter oder Zeiten.") + f'</section>{hinweis}')


# ================================================================== Export

def seite_export(h, query):
    monat = _monat(query)
    wage = h.darf("loehne.sehen")
    d = lv.vorbereitung(monat, wage)
    liste = lv.exporte(monat)
    zeilen = [[esc(e["erstellt_am"][:16]), esc(e["erstellt_von"]), _marke("vollständig", "gruen") if e["vollstaendig"] else _marke("VORLÄUFIG", "rot"), esc(e["dateiname"]), f'{e["groesse"] // 1024 + 1} KB',
               f'<a class="button" href="{PRAEFIX}/export/datei?id={e["id"]}">Herunterladen</a>'] for e in liste]
    erstellen = _form("export-erstellen", _hid(monat=monat) + ('<button class="button primary">Neuen Exportstand erstellen</button>')
                      + ("" if d["vollstaendig"] and d["monat_zu_ende"] else '<span class="vw-klein"> Dieser Monat ist noch nicht vollständig – der Export wird deutlich als VORLÄUFIG gekennzeichnet.</span>'))
    return (f'{_meld(query)}{_kopf(h, "export", "Monatlicher Export (PDF und Tabelle) für den Steuerberater. Es wird nichts automatisch versendet.")}<div class="vw-knopfreihe">{_monat_wahl(monat, PRAEFIX + "/export")}</div>'
            + f'<section class="vw-karte"><h3>Exportstände {esc(monat[5:])}/{esc(monat[:4])}</h3>'
            + ("" if wage else '<p class="vw-klein">Ihnen fehlt das Recht „Löhne und Gehälter sehen“: Der Export enthält nur Stunden und Abwesenheiten, keine Sätze und Beträge.</p>')
            + _tabelle(["Erstellt", "Von", "Stand", "Datei", "Größe", ""], zeilen, "Für diesen Monat gibt es noch keinen Export.") + erstellen
            + '<p class="vw-klein">Spätere Korrekturen erzeugen einen neuen Exportstand; frühere Stände bleiben unverändert erhalten und prüfbar.</p></section>')


# ================================================================== Aufgabenstatistik

def seite_statistik(h, query):
    heute = per.heute()
    von = _p(query, "von") or heute.replace(day=1).isoformat()
    bis = _p(query, "bis") or heute.isoformat()
    standort = _p(query, "standort")
    try:
        st = lv.aufgabenstatistik(von, bis, standort)
    except Fehler as f:
        return f'{_kopf(h, "statistik")}<p class="vw-leer">{esc(str(f))}</p>'
    zeilen = [[esc(z["name"]), z["tages"], z["produktion"], esc(", ".join(f"{k}: {n}" for k, n in z["standorte"].items()) or "–")] for z in st["zeilen"]]
    orte = "".join(f'<option value="{esc(i)}"{" selected" if i == standort else ""}>{esc(n)}</option>' for i, n in _standorte())
    filt = (f'<form method="get" action="{PRAEFIX}/statistik" class="vw-inline-form"><label>Von<input type="date" name="von" value="{esc(von)}"></label><label>Bis<input type="date" name="bis" value="{esc(bis)}"></label>'
            f'<label>Standort<select name="standort"><option value="">alle</option>{orte}</select></label><button class="button">Anzeigen</button></form>')
    return (f'{_meld(query)}{_kopf(h, "statistik", "Erledigte Aufgaben je Mitarbeiter – nur tatsächlich gespeicherte Aktionen.")}{filt}'
            f'<section class="vw-karte"><h3>{esc(_datum(st["von"]))} bis {esc(_datum(st["bis"]))}</h3>'
            + _tabelle(["Mitarbeiter", "#Tagesaufgaben", "#Produktionsaufgaben", "Standorte"], zeilen, "Im Zeitraum wurden keine Aufgaben erledigt.")
            + f'<p>Gesamt: {st["tages"]} Tagesaufgaben, {st["produktion"]} Produktionsaufgaben.</p>'
            '<p class="vw-klein">Alphabetisch sortiert. Das ist eine Zählung, keine Bewertung: keine Rangliste, kein Leistungsvergleich.</p></section>')


def karte_dashboard(h):
    """Karte für die Übersicht der Verwaltung: nur mit dem Recht für Arbeitszeitfreigaben; keine Löhne."""
    if not h.darf(R_ZEITEN):
        return ""
    z = lv.dashboard_zahlen()
    zeilen = [(z["offene_freigaben"], "offene Arbeitszeitfreigaben", PRAEFIX + "/freigaben"), (z["fehlende_enden"], "fehlende Arbeitsenden", PRAEFIX + "/freigaben"),
              (z["auffaellig"], "auffällige Zeitbuchungen", PRAEFIX + "/freigaben"), (z["abwesenheiten_bald"], "Abwesenheiten in 14 Tagen", PRAEFIX + "/urlaub" if h.darf(R_URLAUB) else ""),
              (z["urlaub_offen"], "offene Urlaubsentscheidungen", PRAEFIX + "/urlaub" if h.darf(R_URLAUB) else "")]
    if h.darf(R_LOHN):
        zeilen.append((z["lohnvorbereitung_unvollstaendig"], f"unvollständige Lohnvorbereitung ({z['lohnmonat']})", PRAEFIX + "/lohn?monat=" + z["lohnmonat"]))
    inhalt = "".join(f'<div class="vw-zeile"><b>{n}</b> <span>{esc(t)}</span>' + (f' <a href="{esc(l)}">öffnen</a>' if l and n else "") + "</div>" for n, t, l in zeilen)
    return (f'<section class="vw-karte"><div class="vw-karte-kopf"><h3>Personal</h3><span class="vw-zahl">{z["offene_freigaben"]}</span></div><div class="vw-liste">{inhalt}</div>'
            f'<div class="vw-karte-fuss"><a class="button primary" href="{PRAEFIX}/freigaben">Arbeitszeitfreigaben</a></div></section>')


SEITEN = {PRAEFIX: seite_uebersicht, PRAEFIX + "/person": seite_person, PRAEFIX + "/uebernahme": seite_uebernahme, PRAEFIX + "/freigaben": seite_freigaben, PRAEFIX + "/zeit": seite_zeit,
          PRAEFIX + "/zeiten": seite_zeiten, PRAEFIX + "/urlaub": seite_urlaub, PRAEFIX + "/konto": seite_konto, PRAEFIX + "/lohn": seite_lohn, PRAEFIX + "/export": seite_export,
          PRAEFIX + "/statistik": seite_statistik}
TITEL = {PRAEFIX: "Mitarbeiter", PRAEFIX + "/person": "Mitarbeiter", PRAEFIX + "/uebernahme": "Übernahme", PRAEFIX + "/freigaben": "Arbeitszeitfreigaben", PRAEFIX + "/zeit": "Arbeitszeit",
         PRAEFIX + "/zeiten": "Zeiten", PRAEFIX + "/urlaub": "Urlaub und Abwesenheiten", PRAEFIX + "/konto": "Arbeitszeitkonto", PRAEFIX + "/lohn": "Lohnvorbereitung",
         PRAEFIX + "/export": "Personalexport", PRAEFIX + "/statistik": "Aufgabenstatistik"}
DOWNLOADS = {PRAEFIX + "/export/datei"}
AKTIONEN = set(AKTIONEN_RECHTE)


def download(h, path, query):
    """-> (Bytes, Name, Typ). Rechte prüft die App vorab; hier noch einmal, weil Downloads Löhne enthalten können."""
    if not h.darf(R_EXPORT):
        raise Fehler("Kein Zugriff.")
    i = _p(query, "id")
    if not i.isdigit():
        raise Fehler("Exportstand nicht gefunden.")
    name, daten = lv.export_lesen(i)
    return daten, name, "application/zip"


# ================================================================== Aktionen

def _ids(form):
    return [(int(k[2:]), v) for k, v in form.items() if k.startswith("p_") and k[2:].isdigit()]


def aktion(h, path, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    ziel_seite = PRAEFIX
    benoetigt = AKTIONEN_RECHTE.get(path)
    if benoetigt is None or not all(h.darf(r) for r in benoetigt):
        return ("/admin", "", "Dafür fehlt die Berechtigung.")
    a = path[len(PRAEFIX) + len("/aktion/"):]
    mid = _w(form, "id")
    zurueck = _w(form, "zurueck")
    if not zurueck.startswith(PRAEFIX + "/") and zurueck != PRAEFIX:
        zurueck = ""
    try:
        if a == "person-neu":
            neu = per.neue_person(_w(form, "vorname"), _w(form, "nachname"), wer, beschaeftigungsart=_w(form, "beschaeftigungsart") or "unbestimmt", eintritt=_w(form, "eintritt"))
            return (f"{PRAEFIX}/person?id={neu}", "Person angelegt. Bitte Wochenarbeitszeit und Arbeitstage ergänzen und eine PIN vergeben.", "")
        if a == "person-speichern":
            ziel = f"{PRAEFIX}/person?id={mid}"
            wochen = _w(form, "wochenstunden").replace(",", ".")
            try:
                wochen_min = int(round(float(wochen) * 60)) if wochen else 0
            except ValueError:
                return (ziel, "", "Bitte die Wochenstunden als Zahl eintragen.")
            tage = ",".join(str(n) for n, _t in per.WOCHENTAGE if _w(form, f"tag_{n}"))
            standorte = [i for i, _n in _standorte() if _w(form, f"standort_{i}")]
            werte = {"vorname": _w(form, "vorname"), "nachname": _w(form, "nachname"), "nummer": _w(form, "nummer"), "beschaeftigungsart": _w(form, "beschaeftigungsart"),
                     "verguetungsmodell": _w(form, "verguetungsmodell"), "eintritt": _w(form, "eintritt"), "austritt": _w(form, "austritt"), "wochenstunden_min": wochen_min,
                     "arbeitstage": tage, "arbeitstage_grund": _w(form, "arbeitstage_grund"), "azk_aktiv": bool(_w(form, "azk_aktiv")), "azk_start": (_w(form, "azk_start") + "-01") if _w(form, "azk_start") else ""}
            per.stamm_speichern(mid, werte, wer, standorte)
            return (ziel, "Stammdaten gespeichert.", "")
        if a == "aktiv":
            per.aktiv_setzen(mid, _w(form, "aktiv") == "1", wer, _w(form, "austritt") or None)
            return (f"{PRAEFIX}/person?id={mid}", "Gespeichert. Alle bisherigen Daten bleiben erhalten.", "")
        if a == "verguetung":
            per.verguetung_setzen(mid, _w(form, "modell"), _cent_aus_eingabe(_w(form, "betrag")), _w(form, "gueltig_ab"), _w(form, "grund"), wer)
            return (f"{PRAEFIX}/person?id={mid}", "Neuer Satz eingetragen. Der bisherige Verlauf bleibt erhalten.", "")
        if a in ("pin-setzen", "pin-loeschen"):
            ziel = f"{PRAEFIX}/person?id={mid}"
            person = per.person_laden(mid)
            if not person or H.get("pins") is None:
                return (ziel, "", "Diese Person gibt es nicht.")
            bw = H["pins"]
            if a == "pin-loeschen":
                if bw.pin_loeschen(mid):
                    H["sich"].protokollieren(wer, "Bestellungen", mid, "Bestell-PIN gelöscht (Personalakte)", unternehmen_id=H["unternehmen"](), quelle="AP13")
                    return (ziel, f"Die PIN von {person['name']} wurde gelöscht.", "")
                return (ziel, "", "Für diese Person gibt es keine PIN.")
            fehler = bw.pin_setzen(mid, _w(form, "pin"))
            if fehler:
                return (ziel, "", fehler)
            H["sich"].protokollieren(wer, "Bestellungen", mid, "Bestell-PIN gesetzt (Personalakte)", unternehmen_id=H["unternehmen"](), quelle="AP13")
            return (ziel, f"Die PIN von {person['name']} wurde gespeichert.", "")
        if a == "uebernahme":
            erg = per.uebernehmen(wer)
            return (PRAEFIX + "/uebernahme", f"Übernahme abgeschlossen: {erg['neu']} Person(en) angelegt, {erg['loehne']} Stundenlohn/-löhne verschlüsselt verschoben.", "")
        # ---- Zeiten
        ziel_z = zurueck or PRAEFIX + "/freigaben"
        if a == "bestaetigen":
            zt.bestaetigen(int(_w(form, "id")), _w(form, "version"), wer, trotz_auffaellig=bool(_w(form, "trotz")))
            return (ziel_z, "Arbeitszeit bestätigt.", "")
        if a == "sammel":
            erg = zt.sammel_bestaetigen(_ids(form), wer)
            text = f"{erg['bestaetigt']} Arbeitszeit(en) bestätigt."
            if erg["uebersprungen"]:
                text += f" {len(erg['uebersprungen'])} blieben offen (unvollständig, auffällig oder inzwischen geändert)."
            return (ziel_z, text, "")
        if a == "aendern":
            pausen = [(_w(form, f"pb_{i}"), _w(form, f"pe_{i}")) for i in range(0, 12) if _w(form, f"pb_{i}")]
            zt.aendern(int(_w(form, "id")), _w(form, "version"), _w(form, "beginn"), _w(form, "ende"), pausen, _w(form, "bemerkung"), _w(form, "grund"), wer)
            return (f"{PRAEFIX}/zeit?id={_w(form, 'id')}", "Änderung gespeichert. Die Zeit ist jetzt wieder offen und muss neu bestätigt werden.", "")
        if a == "stornieren":
            zt.stornieren(int(_w(form, "id")), _w(form, "version"), _w(form, "grund"), wer)
            return (PRAEFIX + "/freigaben", "Arbeitszeit storniert (bleibt mit Verlauf erhalten).", "")
        if a == "zuruecknehmen":
            zt.freigabe_zuruecknehmen(int(_w(form, "id")), _w(form, "version"), _w(form, "grund"), wer)
            return (f"{PRAEFIX}/zeit?id={_w(form, 'id')}", "Freigabe zurückgenommen.", "")
        if a == "manuell":
            sid = _w(form, "standort")
            eid = zt.manuell_anlegen(mid, sid, sid, _w(form, "beginn"), _w(form, "ende"), [(_w(form, "pb"), _w(form, "pe"))], "", _w(form, "grund"), wer)
            return (f"{PRAEFIX}/zeit?id={eid}", "Zeit nachgetragen (offen, bitte bestätigen).", "")
        # ---- Urlaub und Abwesenheiten
        if a == "urlaub-festlegen":
            per.urlaub_festlegen(mid, int(_w(form, "jahr")), _w(form, "anspruch"), _w(form, "uebertrag") or "0", wer, _w(form, "notiz"))
            return (f"{PRAEFIX}/urlaub?jahr={_w(form, 'jahr')}", "Urlaubsanspruch festgelegt.", "")
        if a == "urlaub-anpassen":
            per.urlaub_anpassen(mid, int(_w(form, "jahr")), _w(form, "tage"), _w(form, "grund"), wer)
            return (f"{PRAEFIX}/urlaub?jahr={_w(form, 'jahr')}", "Anpassung eingetragen.", "")
        if a == "abw-neu":
            art = _w(form, "art")
            if art == "krank" and not h.darf(R_ABW):
                return (PRAEFIX + "/urlaub", "", "Krankheitsmeldungen dürfen nur Benutzer mit dem Recht „Vertrauliche Abwesenheitsinformationen“ erfassen.")
            stunden = _stunden_text_aus_eingabe(_w(form, "stunden")) if _w(form, "stunden") else None
            aid = per.abwesenheit_anlegen(mid, art, _w(form, "von"), _w(form, "bis"), wer, _w(form, "notiz"), stunden or None, _w(form, "tage_manuell") or None, _w(form, "tage_grund"))
            if _w(form, "sofort"):
                per.abwesenheit_entscheiden(aid, "genehmigt", wer)
                return (PRAEFIX + "/urlaub", "Abwesenheit eingetragen und genehmigt.", "")
            return (PRAEFIX + "/urlaub", "Abwesenheit eingetragen (noch nicht entschieden).", "")
        if a == "abw-entscheiden":
            aid = int(_w(form, "aid"))
            row = [x for x in per.abwesenheiten() if x["id"] == aid]
            if row and row[0]["art"] == "krank" and not h.darf(R_ABW):
                return (PRAEFIX + "/urlaub", "", "Dafür fehlt die Berechtigung.")
            per.abwesenheit_entscheiden(aid, _w(form, "entscheidung"), wer, _w(form, "grund"))
            return (PRAEFIX + "/urlaub", "Entscheidung gespeichert.", "")
        # ---- Konto
        if a == "konto-buchen":
            lv.konto_buchen(mid, _w(form, "monat"), _w(form, "art"), abs(_stunden_text_aus_eingabe(_w(form, "dauer"))), _w(form, "grund"), wer)
            return (f"{PRAEFIX}/konto?person={mid}&monat={_w(form, 'monat')}", "Gebucht.", "")
        if a == "konto-fest":
            lv.konto_festschreiben(mid, _w(form, "monat"), wer, minus_geprueft=bool(_w(form, "minus_geprueft")), grund=_w(form, "grund"))
            return (f"{PRAEFIX}/konto?person={mid}&monat={_w(form, 'monat')}", "Monat festgeschrieben.", "")
        # ---- Export
        if a == "export-erstellen":
            monat = _w(form, "monat")
            name, _daten, vollst = lv.export_erstellen(monat, wer, h.darf("loehne.sehen"))
            return (f"{PRAEFIX}/export?monat={monat}", f"Exportstand erstellt: {name}" + ("" if vollst else " – VORLÄUFIG, nicht vollständig."), "")
    except (Fehler, ValueError) as f:
        ziel_f = zurueck or (f"{PRAEFIX}/zeit?id={mid or _w(form, 'id')}" if a in ("aendern", "zuruecknehmen", "stornieren") else ziel_seite)
        if a == "person-speichern":
            ziel_f = f"{PRAEFIX}/person?id={mid}"
        return (ziel_f, "", str(f) if isinstance(f, Fehler) else "Bitte die Eingaben prüfen (Zahl oder Datum ungültig).")
    return (PRAEFIX, "", "Unbekannte Aktion.")


# ================================================================== Standortgerät: PIN-Zeiterfassung

SITZUNG_SEKUNDEN = 120


def _sitzung_zeichen(mid, ort, bis):
    daten = f"{mid}|{ort}|{bis}"
    return base64.urlsafe_b64encode(daten.encode()).decode() + "." + hmac.new(str(H["geheimnis"]).encode(), (daten + "|zeit").encode(), hashlib.sha256).hexdigest()[:32]


def _sitzung_pruefen(text, ort):
    try:
        roh, _, mac = str(text).partition(".")
        daten = base64.urlsafe_b64decode(roh.encode()).decode()
        mid, o, bis = daten.split("|")
        if not hmac.compare_digest(mac, hmac.new(str(H["geheimnis"]).encode(), (daten + "|zeit").encode(), hashlib.sha256).hexdigest()[:32]):
            return None
        if o != ort or int(bis) < time.time():
            return None
        return mid
    except (ValueError, UnicodeDecodeError):
        return None


WUNSCH_TEXT = {"beginn": "Zum Einstempeln bitte die persönliche PIN eingeben.", "ende": "Zum Ausstempeln bitte die persönliche PIN eingeben."}


def _wunsch(w):
    return w if w in WUNSCH_TEXT else ""


def _pin_seite(ort, meldung="", fehler="", wunsch=""):
    wunsch = _wunsch(wunsch)
    lead = f'<p class="zeit-lead"><b>{esc(WUNSCH_TEXT[wunsch])}</b></p>' if wunsch else ""
    m = f'<p class="success">{esc(meldung)}</p>' if meldung else ""
    f = f'<p class="error">{esc(fehler)}</p>' if fehler else ""
    return (f'<section class="box"><h2>Zeiterfassung – {esc(ort[1])}</h2>{m}{f}<form method="post" action="/standort/zeit/aktion" class="zeit-pin">'
            f'{lead}<input type="hidden" name="aktion" value="anmelden"><input type="hidden" name="wunsch" value="{esc(wunsch)}"><label>Persönliche PIN<input class="pin-eingabe" name="pin" type="password" inputmode="numeric" autocomplete="off" autofocus required></label>'
            '<button class="button primary">Weiter</button></form><p class="muted">Nach der PIN sehen Sie Ihren aktuellen Stand und können Arbeitsbeginn und Arbeitsende buchen.</p></section>')


def standort_seite(ort, query):
    """``ort`` = (id, name). Zeigt nur die PIN-Eingabe – keine Namen, keine Zeiten anderer Personen."""
    return _pin_seite(ort, _p(query, "msg"), _p(query, "error"), _p(query, "wunsch"))


def _status_seite(ort, mid, meldung="", fehler="", orte=None, wunsch="", eingestempelt=False):
    p = H["mitarbeiter"].nach_id(mid)
    if not p:
        return _pin_seite(ort, fehler="Bitte die PIN neu eingeben.")
    s = zt.status(mid)
    bis = int(time.time()) + SITZUNG_SEKUNDEN
    sitz = _sitzung_zeichen(mid, ort[0], bis)

    def knopf(art, text, primaer=False):
        return (f'<form method="post" action="/standort/zeit/aktion" class="zeit-knopf"><input type="hidden" name="aktion" value="buchen"><input type="hidden" name="art" value="{art}">'
                f'<input type="hidden" name="sitzung" value="{esc(sitz)}"><input type="hidden" name="token" value="{os.urandom(8).hex()}">'
                f'<button class="button{" primary" if primaer else ""}" style="min-height:64px;min-width:220px;font-size:1.2rem">{esc(text)}</button></form>')
    wunsch = _wunsch(wunsch)
    aktionen, hinweis = "", ""
    if s["zustand"] == "aus":
        aktionen = knopf("beginn", "Arbeitsbeginn", True)
        if wunsch == "ende":
            hinweis = "Sie sind noch nicht eingestempelt."
    elif s["zustand"] == "arbeit":
        # Pausen werden am Standortgerät nicht mehr gebucht (Betreiber, 29.12.2026); nachtragen kann sie die Verwaltung.
        aktionen = knopf("ende", "Arbeitsende", True)
        if wunsch == "beginn":
            hinweis = "Sie sind bereits eingestempelt."
    else:       # nur noch für eine Pause, die vor der Umstellung begonnen wurde: sonst ließe sich die Schicht nicht beenden
        aktionen = knopf("pause_ende", "Pause beenden", True)
        if wunsch in ("beginn", "ende"):
            hinweis = "Sie sind gerade in der Pause."
    bem = ('<form method="post" action="/standort/zeit/aktion" class="zeit-bem"><input type="hidden" name="aktion" value="bemerkung"><input type="hidden" name="sitzung" value="' + esc(sitz) + '">'
           '<label>Bemerkung zu heute (optional)<input name="bemerkung" maxlength="200"></label><button class="button">Bemerkung speichern</button></form>') if s["zustand"] != "aus" else ""
    m = f'<p class="success">{esc(meldung)}</p>' if meldung else ""
    f = f'<p class="error">{esc(fehler)}</p>' if fehler else ""
    extra = ""
    if s["zustand"] != "aus":
        pausen = f' · Pausen: {s["pausen"]} ({s["pause_min"]} Min.)' if s["pausen"] else ""
        extra = f'<p>Bisher netto: <b>{esc(_st(s["netto_bisher_min"]))}</b>{pausen}</p>'
    else:
        extra = f'<p>Heute bereits gearbeitet: <b>{esc(_st(s["heute_netto_min"]))}</b></p>'
    fenster = H["nachricht_hinweis"](p["name"], sitz) if eingestempelt else ""
    return (f'<meta http-equiv="refresh" content="{SITZUNG_SEKUNDEN};url=/standort/zeit">{fenster}<section class="box"><h2>Hallo {esc(p["name"])}</h2>{m}{f}<p style="font-size:1.3rem"><b>{esc(s["text"])}</b></p>{f'<p class="zeit-lead">{esc(hinweis)}</p>' if hinweis else ''}{extra}'
            f'<div class="vw-knopfreihe">{aktionen}</div>{bem}<p><a class="button" href="/standort/zeit">Fertig – nächste Person</a></p>'
            f'<p class="muted">Diese Seite kehrt nach {SITZUNG_SEKUNDEN // 60} Minuten von selbst zur PIN-Eingabe zurück.</p></section>')


def standort_post(ort, form):
    """Antwort auf eine Eingabe am Standortgerät: -> HTML-Körper (immer, kein Weiterleiten – so bleibt die PIN nirgends in einer Adresse)."""
    a = _w(form, "aktion")
    if a == "anmelden":
        person, fehler, _wartezeit = H["pin_zuordnen"](_w(form, "pin"), ort[0])
        if not person:
            return _pin_seite(ort, fehler=fehler, wunsch=_w(form, "wunsch"))
        return _status_seite(ort, person["id"], wunsch=_w(form, "wunsch"))
    mid = _sitzung_pruefen(_w(form, "sitzung"), ort[0])
    if not mid:
        return _pin_seite(ort, fehler="Die Sitzung ist abgelaufen. Bitte die PIN neu eingeben.")
    try:
        if a == "buchen":
            erg = zt.stempeln(mid, ort[0], ort[1], _w(form, "art"), "", _w(form, "token"))
            return _status_seite(ort, mid, meldung=erg["meldung"] + (" (war schon gebucht)" if erg["doppelt"] else ""), eingestempelt=_w(form, "art") == "beginn")
        if a == "bemerkung":
            zt.bemerkung_anfuegen(mid, ort[1], _w(form, "bemerkung"))
            return _status_seite(ort, mid, meldung="Bemerkung gespeichert.")
    except Fehler as f:
        return _status_seite(ort, mid, fehler=str(f))
    return _pin_seite(ort)
