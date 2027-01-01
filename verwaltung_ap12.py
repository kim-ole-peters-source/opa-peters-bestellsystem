#!/usr/bin/env python3
"""AP12 – Seiten der Benachrichtigungszentrale, Einstellungen, Geräte und die globale Suche (Kopfleiste, Ergebnisseite, Schnittstelle).

Jede Person sieht nur Meldungen und Treffer, für die ihre Rechte im aktuellen Unternehmen reichen; das Unternehmen kommt aus der Sitzung.
Die Seiten verlangen kein eigenes Recht (jede angemeldete Person hat eine Zentrale) – der *Inhalt* wird nach Recht gefiltert.
"""
import html
from datetime import datetime

import benachrichtigungen as bn
import suche_global as sg
import sammelbearbeitung as sb

H = {}
PRAEFIX = "/admin/benachrichtigungen"
SEITEN_PFADE = {PRAEFIX, PRAEFIX + "/einstellungen", "/admin/suche"}
AKTIONEN = {PRAEFIX + "/aktion/" + a for a in ("gelesen", "ungelesen", "alle-gelesen", "einstellungen", "geraet-test", "geraet-entfernen", "geraet-widerrufen", "ungueltige-entfernen", "abgleichen")}


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _p(query, name, standard=""):
    return (query.get(name, [standard])[0] or standard).strip()


def _ctx(h):
    """(Unternehmen, Benutzer-ID oder 0, Rechte) – alles aus der Sitzung."""
    person = h.angemeldeter_benutzer()
    return h.aktuelles_unternehmen(), (person["id"] if person else 0), set(h.aktuelle_rechte())


def _hat_konto(h):
    return h.angemeldeter_benutzer() is not None


# ------------------------------------------------------------------ Kopfleiste

def leiste_suche():
    return ('<div class="leiste-suche" role="search"><form action="/admin/suche" method="get" autocomplete="off">'
            '<input type="search" name="q" id="gsuche" maxlength="80" aria-label="Globale Suche" placeholder="Suchen – Aufträge, Artikel, Lieferanten …" '
            'aria-controls="gsuche-liste" aria-expanded="false" autocomplete="off" spellcheck="false">'
            '</form><div id="gsuche-liste" class="gsuche-liste" role="listbox" aria-label="Suchergebnisse" hidden></div></div>')


def glocke(h, alt_zeilen=""):
    """Glocke mit echter Zahl ungelesener, noch offener Meldungen. Notfallzugang: nur die bisherigen Zähler."""
    if h is None or not _hat_konto(h):
        zahl = ""
        inhalt = alt_zeilen or '<p class="leer">Nichts Neues.</p>'
        titel = "Neu"
    else:
        uid, bid, rechte = _ctx(h)
        try:
            z = bn.zaehler(uid, bid, rechte)
            ungelesen = bn.liste(uid, bid, rechte, "ungelesen", grenze=6)
        except Exception:
            z, ungelesen = {"ungelesen": 0, "offen": 0, "kritisch": 0}, []
        n = z["ungelesen"]
        zahl = f'<span class="zahl{" kritisch" if z["kritisch"] else ""}" id="glocke-zahl">{n if n < 100 else "99+"}</span>' if n else '<span class="zahl" id="glocke-zahl" hidden>0</span>'
        zeilen = "".join(f'<a href="{PRAEFIX}/oeffnen?id={m["id"]}"><span>{"⚠ " if m["kritisch"] else ""}{esc(m["titel"])}</span><small>{esc(m["bereich"])}</small></a>' for m in ungelesen) or '<p class="leer">Nichts Ungelesenes.</p>'
        inhalt = zeilen + f'<a class="alle" href="{PRAEFIX}"><span>Alle Meldungen ansehen</span><b>{z["offen"]} offen</b></a>' + alt_zeilen
        titel = "Meldungen"
    return (f'<details class="glocke"><summary class="leiste-icon" aria-label="Meldungen"><svg viewBox="0 0 24 24"><path d="M6 17V11a6 6 0 1112 0v6l2 2H4zM10 21a2 2 0 004 0"/></svg>{zahl}</summary>'
            f'<div class="leiste-menue-box"><h4>{titel}</h4>{inhalt}</div></details>')


# ------------------------------------------------------------------ Seiten

def _reiter():
    return [("zentrale", "Meldungen", PRAEFIX), ("einstellungen", "Einstellungen und Geräte", PRAEFIX + "/einstellungen")]


def _kopf(aktiv, unter=""):
    return H["admin_kopf"]("Benachrichtigungen", unter, "", reiter=_reiter(), aktiv=aktiv)


def _meld(query):
    return H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))


def _zeit(ts):
    try:
        return datetime.strptime(str(ts)[:19], "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return str(ts or "")


FILTER = [("offen", "Offen"), ("ungelesen", "Ungelesen"), ("erledigt", "Erledigt"), ("alle", "Alle")]


def seite_zentrale(h, query):
    uid, bid, rechte = _ctx(h)
    f = _p(query, "filter", "offen")
    f = f if f in dict(FILTER) else "offen"
    art = _p(query, "art")
    art = art if art in bn.ARTEN else ""
    z = bn.zaehler(uid, bid, rechte)
    eintraege = bn.liste(uid, bid, rechte, f, art)
    reiter = "".join(f'<a class="button{" primary" if k == f else ""}" href="{PRAEFIX}?filter={k}{"&art=" + esc(art) if art else ""}">{esc(n)}</a> ' for k, n in FILTER)
    arten = "".join(f'<option value="{esc(a)}"{" selected" if a == art else ""}>{esc(bn.ARTEN[a].titel)}</option>' for a in bn.sichtbare_arten(rechte))
    zeilen = []
    for m in eintraege:
        status = []
        status.append('<span class="vw-marke rot" style="color:var(--st-fehler-fg);font-weight:600">kritisch</span>' if m["kritisch"] and m["offen"] else "")
        status.append("<span class='bn-gelesen'>gelesen</span>" if m["gelesen"] else "<b class='bn-neu'>ungelesen</b>")
        status.append(("<span class='bn-offen'>noch nicht gedruckt oder abgelegt</span>" if m["art"] == "kundenbestellung_neu" else "<span class='bn-offen'>Aufgabe offen</span>") if m["offen"] else f"<span class='bn-erledigt'>erledigt {esc(_zeit(m['erledigt_am']))}</span>")
        knopf = (f'<form method="post" action="{PRAEFIX}/aktion/{"ungelesen" if m["gelesen"] else "gelesen"}" class="vw-inline-form"><input type="hidden" name="id" value="{m["id"]}">'
                 f'<input type="hidden" name="zurueck" value="{esc(f)}"><button class="button" type="submit">{"Als ungelesen markieren" if m["gelesen"] else "Als gelesen markieren"}</button></form>')
        zeilen.append(f'<tr class="{"bn-zeile-neu" if not m["gelesen"] and m["offen"] else ""}"{sb.zeile("meldungen", m["id"])}><td><b>{esc(m["titel"])}</b><br><span class="vw-klein">{esc(m["art_titel"])}{" · " + esc(m["detail"]) if m["detail"] else ""} · seit {esc(_zeit(m["erstellt_am"]))}</span></td>'
                      f'<td>{esc(m["bereich"])}</td><td>{" ".join(s for s in status if s)}</td>'
                      f'<td><a class="button primary" href="{PRAEFIX}/oeffnen?id={m["id"]}">Öffnen</a> {knopf}</td></tr>')
    tabelle = ('<div class="vw-tabelle-wrap"><table class="vw-tabelle bn-tabelle"><tr><th>Meldung</th><th>Bereich</th><th>Stand</th><th></th></tr>' + "".join(zeilen) + "</table></div>") if zeilen else \
        '<p class="vw-klein">Keine Meldungen in dieser Ansicht.</p>'
    kopf = _kopf("zentrale", "Hinweise aus allen Bereichen, für die Sie berechtigt sind. <b>Gelesen ist nicht erledigt:</b> eine Aufgabe bleibt offen, bis sie im jeweiligen Bereich wirklich erledigt wird. Reine Informationen erfordern keine Bestätigung.")
    ausgabe = (f'{kopf}{_meld(query)}<section class="vw-karte"><div class="vw-knopfreihe">{reiter}'
               f'<form method="get" action="{PRAEFIX}" class="vw-inline-form"><input type="hidden" name="filter" value="{esc(f)}"><label>Art <select name="art" onchange="this.form.submit()"><option value="">alle</option>{arten}</select></label></form></div>'
               f'<p class="vw-klein">{z["ungelesen"]} ungelesen · {z["offen"]} offen{" · <b>" + str(z["kritisch"]) + " kritisch</b>" if z["kritisch"] else ""}</p>{tabelle}'
               f'<div class="vw-knopfreihe"><form method="post" action="{PRAEFIX}/aktion/alle-gelesen"><button class="button" type="submit">Alle als gelesen markieren</button></form>'
               f'<form method="post" action="{PRAEFIX}/aktion/abgleichen"><button class="button" type="submit">Jetzt aktualisieren</button></form></div></section>') + sb.leiste(h, "meldungen")
    return ausgabe


def _geraet_zeile(g):
    if g["ungueltig_seit"]:
        status = '<span style="color:var(--st-fehler-fg);font-weight:600">ungültig – bitte auf dem Gerät neu aktivieren oder entfernen</span>' + (f'<br><small>{esc(g["letzter_fehler"])}</small>' if g["letzter_fehler"] else "")
    elif not g["aktiv"]:
        status = '<span style="color:var(--op-muted);font-weight:600">pausiert (Push widerrufen)</span>'
    elif g["fehler_zaehler"]:
        status = f'<span style="color:var(--op-muted);font-weight:600">aktiv, zuletzt Fehler: {esc(g["letzter_fehler"])}</span>'
    else:
        status = '<span style="color:var(--st-ok-fg);font-weight:600">aktiv</span>'
    erfolg = esc(_zeit(g["letzter_erfolg_am"])) if g["letzter_erfolg_am"] else "noch nie"
    kn = (f'<form method="post" action="{PRAEFIX}/aktion/geraet-test" class="vw-inline-form"><input type="hidden" name="id" value="{g["id"]}"><button class="button" type="submit"{"" if g["aktiv"] else " disabled"}>Testnachricht</button></form> '
          f'<form method="post" action="{PRAEFIX}/aktion/geraet-widerrufen" class="vw-inline-form"><input type="hidden" name="id" value="{g["id"]}"><button class="button" type="submit"{"" if g["aktiv"] else " disabled"}>Push widerrufen</button></form> '
          f'<form method="post" action="{PRAEFIX}/aktion/geraet-entfernen" class="vw-inline-form" data-vw-confirm="Dieses Gerät entfernen?"><input type="hidden" name="id" value="{g["id"]}"><button class="danger" type="submit">Entfernen</button></form>')
    return f'<tr><td><b>{esc(g["bezeichnung"])}</b><br><span class="vw-klein">registriert {esc(_zeit(g["erstellt_am"]))}</span></td><td>{status}</td><td>{erfolg}</td><td>{kn}</td></tr>'


def seite_einstellungen(h, query):
    uid, bid, rechte = _ctx(h)
    k = H["push_konfig"]()
    bereit = bool(k.get("simulation") or k.get("konfiguriert"))
    kopf = _kopf("einstellungen", "Was Sie als Push-Nachricht bekommen – und auf welchen Geräten.")
    if not bid:
        return kopf + _meld(query) + '<section class="vw-karte"><p>Einstellungen und Geräte gibt es nur mit einem persönlichen Konto (nicht über den Notfallzugang).</p></section>'
    einst = bn.einstellungen(bid, rechte)
    zeilen = []
    letzter_bereich = ""
    for a, s in einst.items():
        d = bn.ARTEN[a]
        if d.bereich != letzter_bereich:
            zeilen.append(f'<tr class="bn-bereich"><th colspan="3">{esc(d.bereich)}</th></tr>')
            letzter_bereich = d.bereich
        hinweis = ' <span class="vw-klein">(bleibt in der Verwaltung immer sichtbar)</span>' if d.kritisch else ""
        zeilen.append(f'<tr><td>{esc(d.titel)}{hinweis}</td><td><label class="vw-haken-zeile"><input type="checkbox" name="push_{esc(a)}" value="1"{" checked" if s["push"] else ""}> Push</label></td>'
                      f'<td><label class="vw-haken-zeile"><input type="checkbox" name="zus_{esc(a)}" value="1"{" checked" if s["zusammenfassung"] else ""}> nur täglich zusammengefasst</label></td></tr>')
    tab = (f'<form method="post" action="{PRAEFIX}/aktion/einstellungen" class="vw-formular"><div class="vw-tabelle-wrap"><table class="vw-tabelle bn-tabelle"><tr><th>Meldung</th><th>Sofort per Push</th><th>Sammelmeldung</th></tr>'
           + "".join(zeilen) + '</table></div><p class="vw-klein">Diese Einstellungen betreffen nur Push-Nachrichten. Offene Aufgaben und Meldungen in der Verwaltung bleiben unabhängig davon sichtbar. '
           'Die tägliche Sammelmeldung (nach 7 Uhr) nennt nur eine Anzahl, keinen Inhalt.</p><button class="primary" type="submit">Einstellungen speichern</button></form>')
    geraete = bn.geraete(bid)
    gz = "".join(_geraet_zeile(g) for g in geraete)
    gtab = (f'<div class="vw-tabelle-wrap"><table class="vw-tabelle bn-tabelle"><tr><th>Gerät</th><th>Stand</th><th>Letzte erfolgreiche Zustellung</th><th></th></tr>{gz}</table></div>') if geraete else '<p class="vw-klein">Noch kein Gerät eingerichtet.</p>'
    ungueltige = any(g["ungueltig_seit"] for g in geraete)
    aufraeumen = (f'<form method="post" action="{PRAEFIX}/aktion/ungueltige-entfernen" class="vw-inline-form"><button class="button" type="submit">Ungültige Geräte entfernen</button></form>' if ungueltige else "")
    server = ("" if bereit else '<div class="vw-meldung fehler">Push ist auf dem Server noch nicht eingerichtet (Schlüssel fehlen). Meldungen in der Verwaltung funktionieren trotzdem.</div>')
    if k.get("simulation"):
        server = '<div class="vw-meldung ok">Testbetrieb: Push-Nachrichten werden nur simuliert und nicht an echte Geräte gesendet.</div>'
    aktivieren = ('<section class="vw-karte" id="push-aktivieren"><h3>Dieses Gerät einrichten</h3>'
                  '<p id="push-status" class="vw-klein">Prüfe, ob dieses Gerät Push unterstützt …</p>'
                  '<div class="vw-knopfreihe"><button class="primary" type="button" id="push-an" disabled>Push auf diesem Gerät aktivieren</button></div>'
                  '<p class="vw-klein">Die Erlaubnis selbst gibt und entzieht nur der Browser bzw. das Gerät. „Push widerrufen“ in der Liste beendet das Senden von unserer Seite aus.</p></section>')
    anleitung = ('<details class="vw-karte bn-einklapp" open data-mobil-zu><summary><h3>So aktivieren Sie Push je Gerät</h3></summary><ul class="bn-anleitung">'
                 '<li><b>iPhone und iPad (iOS/iPadOS 16.4 oder neuer):</b> Seite in <b>Safari</b> öffnen → Teilen-Symbol → „Zum Home-Bildschirm“ → die App <b>vom Home-Bildschirm aus</b> öffnen, anmelden, hierher kommen und „Push auf diesem Gerät aktivieren“ tippen. Im normalen Safari-Tab ist Push auf iOS nicht möglich.</li>'
                 '<li><b>MacBook / Desktop:</b> Chrome, Edge oder Firefox: Seite öffnen, anmelden, Knopf oben tippen und die Browser-Frage mit „Erlauben“ beantworten. Safari (macOS 13 oder neuer) funktioniert ebenfalls; bei Safari am besten über „Zum Dock hinzufügen“.</li>'
                 '<li><b>Android:</b> Chrome; optional „App installieren“. Nachrichten kommen auch bei geschlossener Seite.</li>'
                 '<li><b>Grenzen:</b> Ist das Gerät aus, ohne Netz oder im Energiesparmodus, kann die Nachricht später oder gar nicht ankommen. Nachrichten erscheinen, wenn die Seite geschlossen ist – sofern Betriebssystem und Browser das erlauben. Die Zustellung wird nicht garantiert; maßgeblich bleibt die Zentrale in der Verwaltung.</li>'
                 '<li><b>Vertraulichkeit:</b> Auf dem Sperrbildschirm steht nur ein neutraler Satz, z. B. „Eine neue Kundenbestellung ist eingegangen.“ – keine Namen, Beträge, Löhne oder Diagnosen. Details sieht man erst nach dem Öffnen und der Anmeldung.</li></ul></details>')
    status = bn.zustellstatus(bid)
    st_zeilen = "".join(f'<tr><td>{esc(bn.ARTEN[z["art"]].titel)}</td><td>{esc({"gesendet": "gesendet", "offen": "wartet", "wiederholung": "wird wiederholt", "fehlgeschlagen": "fehlgeschlagen", "ungueltig": "Gerät ungültig", "abgebrochen": "nicht gesendet"}.get(z["status"], z["status"]))}</td>'
                        f'<td>{z["versuche"]}</td><td>{esc(z["letzter_fehler"])}</td></tr>' for z in status if z["art"] in bn.ARTEN)
    st_tab = (f'<details class="vw-karte bn-einklapp" open data-mobil-zu><summary><h3>Letzte Sendungen an meine Geräte</h3></summary><div class="vw-tabelle-wrap"><table class="vw-tabelle bn-tabelle"><tr><th>Meldung</th><th>Technischer Sendestand</th><th>Versuche</th><th>Hinweis</th></tr>{st_zeilen}</table></div>'
              '<p class="vw-klein">„Gesendet“ heißt nur: der Push-Dienst hat die Nachricht angenommen. Es ist kein Nachweis, dass sie gelesen wurde.</p></details>') if st_zeilen else ""
    return (f'{kopf}{_meld(query)}{server}<details class="vw-karte bn-einklapp" open id="geraete"><summary><h3>Meine Geräte ({len(geraete)})</h3></summary>{gtab}<div class="vw-knopfreihe">{aufraeumen}</div></details>{aktivieren}'
            f'<details class="vw-karte bn-einklapp" open data-mobil-zu><summary><h3>Welche Meldungen als Push? ({len(einst)})</h3></summary>{tab}</details>{st_tab}{anleitung}'
            f'<script src="/static/push-geraete.js?v={esc(H["ASSET_VERSION"])}" defer></script>')


def seite_suche(h, query):
    uid, bid, rechte = _ctx(h)
    q = _p(query, "q")[:sg.MAX_LAENGE]
    kopf = H["admin_kopf"]("Suche", "Gesucht wird nur in Bereichen, für die Sie berechtigt sind.", "")
    formular = (f'<form method="get" action="/admin/suche" class="vw-formular vw-knopfreihe"><input type="search" name="q" value="{esc(q)}" maxlength="80" aria-label="Suchbegriff" autofocus placeholder="Suchbegriff">'
                '<button class="primary" type="submit">Suchen</button></form>')
    if not q:
        return f'{kopf}<section class="vw-karte">{formular}<p class="vw-klein">Gefunden werden Teile von Wörtern und Nummern, Groß-/Kleinschreibung spielt keine Rolle, Umlaute dürfen als ae/oe/ue geschrieben werden, und kleine Tippfehler werden verziehen.</p></section>'
    erg = sg.suchen(uid, rechte, q, je_bereich=sg.JE_BEREICH_SEITE)
    if len(sg.falten(q).replace(" ", "")) < sg.MIN_LAENGE:
        inhalt = f'<p class="vw-klein">Bitte mindestens {sg.MIN_LAENGE} Zeichen eingeben.</p>'
    elif not erg["gruppen"]:
        inhalt = '<p>Keine Treffer. Versuchen Sie einen kürzeren Begriff oder eine Nummer. Es werden nur Bereiche durchsucht, für die Ihr Konto berechtigt ist.</p>'
    else:
        inhalt = ""
        for g in erg["gruppen"]:
            inhalt += (f'<section class="vw-karte"><h3>{esc(g["titel"])} <span class="vw-klein">· {esc(g["gruppe"])}</span></h3><ul class="gsuche-seite">'
                       + "".join(f'<li><a href="{esc(t["link"])}"><b>{esc(t["titel"])}</b></a><br><span class="vw-klein">{esc(t["untertitel"])}</span></li>' for t in g["treffer"])
                       + "</ul>" + ('<p class="vw-klein">Weitere Treffer vorhanden – bitte den Suchbegriff genauer fassen.</p>' if g["mehr"] else "") + "</section>")
    return f'{kopf}<section class="vw-karte">{formular}</section>{inhalt}'


SEITEN = {PRAEFIX: seite_zentrale, PRAEFIX + "/einstellungen": seite_einstellungen, "/admin/suche": seite_suche}
TITEL = {PRAEFIX: "Benachrichtigungen", PRAEFIX + "/einstellungen": "Benachrichtigungen – Einstellungen", "/admin/suche": "Suche"}


# ------------------------------------------------------------------ Öffnen aus einer Meldung / Push

def oeffnen(h, query):
    """Markiert die Meldung für diese Person als gelesen und gibt das Ziel zurück (nur nach Prüfung von Anmeldung, Unternehmen und Recht). Erledigt nie die Aufgabe."""
    uid, bid, rechte = _ctx(h)
    try:
        eid = int(_p(query, "id"))
    except ValueError:
        return PRAEFIX + "?error=Diese+Meldung+gibt+es+nicht."
    m = bn.ereignis_fuer(uid, bid, rechte, eid)
    if not m:
        return PRAEFIX + "?error=" + H["quote"]("Diese Meldung ist nicht (mehr) für Sie sichtbar.")
    bn.als_gelesen(uid, bid, rechte, eid)
    ziel = m["link"] or PRAEFIX
    return ziel if ziel.startswith("/admin/") and not ziel.startswith("//") else PRAEFIX


# ------------------------------------------------------------------ Schnittstellen (JSON)

def api_suche(h, query):
    uid, bid, rechte = _ctx(h)
    q = _p(query, "q")
    bereich = _p(query, "bereich")
    try:
        limit = max(1, min(int(_p(query, "limit", str(sg.JE_BEREICH_KURZ))), sg.JE_BEREICH_SEITE))
    except ValueError:
        limit = sg.JE_BEREICH_KURZ
    erg = sg.suchen(uid, rechte, q, je_bereich=limit, nur_bereich=bereich if bereich in sg.BEREICH else "")
    return {"ok": True, **erg}, 200


def api_zaehler(h, query):
    uid, bid, rechte = _ctx(h)
    return {"ok": True, **bn.zaehler(uid, bid, rechte)}, 200


def api_konfig(h, query):
    k = H["push_konfig"]()
    return {"ok": True, "enabled": bool(k.get("simulation") or k.get("konfiguriert")), "publicKey": k.get("oeffentlich", ""), "kennung": bn.kennung(k.get("oeffentlich", "")), "konto": _hat_konto(h),
            "hinweis": ("" if (k.get("paar") or {}).get("status", "ok") in ("ok", "fehlt") else k["paar"]["text"])}, 200


def api_geraet(h, payload):
    uid, bid, rechte = _ctx(h)
    if not bid:
        return {"ok": False, "error": "Push gibt es nur mit einem persönlichen Konto."}, 403
    sub = payload.get("subscription") if isinstance(payload.get("subscription"), dict) else payload
    try:
        gid = bn.geraet_registrieren(bid, uid, sub, h.headers.get("User-Agent", ""), str(payload.get("bezeichnung") or ""),
                                  str(payload.get("applicationServerKey") or "")[:200])
    except bn.GeraetFehler as fehler:
        return {"ok": False, "error": str(fehler)}, 400
    H["protokoll"](h.ap02_wer(), "benachrichtigungen", f"geraet:{gid}", "Push-Gerät eingerichtet", unternehmen_id=uid)
    return {"ok": True, "id": gid}, 200


def api_geraet_entfernen(h, payload):
    uid, bid, rechte = _ctx(h)
    if not bid:
        return {"ok": False, "error": "Nicht angemeldet."}, 403
    bn.geraet_entfernen_nach_endpoint(bid, str(payload.get("endpoint") or ""))
    return {"ok": True}, 200


# ------------------------------------------------------------------ Aktionen (Formulare)

def aktion(h, path, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    uid, bid, rechte = _ctx(h)
    name = path.rsplit("/", 1)[-1]

    def wert(k):
        v = form.get(k, "")
        return "" if v is None or hasattr(v, "content") else str(v).strip()

    zurueck = PRAEFIX + (f"?filter={wert('zurueck')}" if wert("zurueck") in dict(FILTER) else "")
    try:
        if name in ("gelesen", "ungelesen"):
            ok = bn.als_gelesen(uid, bid, rechte, int(wert("id") or 0), gelesen=(name == "gelesen"))
            return zurueck, "", "" if ok else "Diese Meldung ist für Sie nicht sichtbar."
        if name == "alle-gelesen":
            return PRAEFIX, f"{bn.alle_gelesen(uid, bid, rechte)} Meldung(en) als gelesen markiert. Offene Aufgaben bleiben offen.", ""
        if name == "abgleichen":
            e = bn.einmal(uid)
            return PRAEFIX, "Die Meldungen wurden aktualisiert." if not e["fehler"] else "", ("Aktualisiert, aber mit Fehlern in: " + "; ".join(e["fehler"])[:200]) if e["fehler"] else ""
        if not bid:
            return PRAEFIX, "", "Einstellungen und Geräte gibt es nur mit einem persönlichen Konto."
        ziel = PRAEFIX + "/einstellungen"
        if name == "einstellungen":
            werte = {a: {"push": wert("push_" + a) == "1", "zusammenfassung": "taeglich" if wert("zus_" + a) == "1" else ""} for a in bn.ARTEN}
            bn.einstellungen_speichern(bid, rechte, werte)
            H["protokoll"](wer, "benachrichtigungen", f"einstellungen:{bid}", "Push-Einstellungen geändert", unternehmen_id=uid)
            return ziel, "Die Einstellungen wurden gespeichert.", ""
        gid = int(wert("id") or 0)
        if name == "geraet-test":
            ok, text = bn.test_senden(bid, gid)
            return ziel, text if ok else "", "" if ok else text
        if name == "geraet-widerrufen":
            bn.geraet_widerrufen(bid, gid)
            H["protokoll"](wer, "benachrichtigungen", f"geraet:{gid}", "Push-Gerät widerrufen", unternehmen_id=uid)
            return ziel, "Push für dieses Gerät wurde widerrufen. Es bekommt keine Nachrichten mehr.", ""
        if name == "geraet-entfernen":
            bn.geraet_entfernen(bid, gid)
            H["protokoll"](wer, "benachrichtigungen", f"geraet:{gid}", "Push-Gerät entfernt", unternehmen_id=uid)
            return ziel, "Das Gerät wurde entfernt.", ""
        if name == "ungueltige-entfernen":
            return ziel, f"{bn.ungueltige_entfernen(bid)} ungültige(s) Gerät(e) entfernt.", ""
    except bn.GeraetFehler as fehler:
        return PRAEFIX + "/einstellungen", "", str(fehler)
    except ValueError:
        return PRAEFIX, "", "Ungültige Angabe."
    return PRAEFIX, "", "Unbekannte Aktion."
