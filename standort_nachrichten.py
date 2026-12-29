#!/usr/bin/env python3
"""Nachrichten am Standortgerät – nur mit persönlicher PIN (Auftrag des Betreibers vom 29.12.2026).

Ablauf wie bei der Zeiterfassung: PIN eingeben, dann öffnen sich nur die eigenen Nachrichten. Die PIN steht nie in einer Adresse;
nach der Eingabe gilt ein kurzlebiges, unterschriebenes Zeichen (dasselbe wie bei der Zeiterfassung, ``verwaltung_ap11``).
Eine Person sieht ihre Nachrichten an jedem Standort ihres Unternehmens, weil die PIN sie eindeutig ausweist.
Gespeichert wird weiter in ``cockpit_messages`` (keine neue Tabelle).
"""
import html
import threading
import time

import datenbank as dbk

H = {}
SITZUNG_SEKUNDEN = 600          # Zeit zum Lesen und Antworten; ohne Eingabe kehrt die Seite schon nach RUHE_SEKUNDEN zur PIN zurück
RUHE_SEKUNDEN = 180
MAX_ZEICHEN = 2000
_GESENDET = {}                  # Vorgangskennung -> Zeit: Neuladen der Seite verschickt eine Antwort nicht ein zweites Mal
_SPERRE = threading.Lock()


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _w(form, name):
    wert = form.get(name, "")
    return str(wert if wert is not None and not hasattr(wert, "content") else "").strip()


def _con():
    return dbk.verbinden(H["db_pfad"])


def ungelesen(name):
    """Zahl der ungelesenen Nachrichten aus der Verwaltung für diese Person (alle Standorte des Unternehmens)."""
    con = _con()
    try:
        return int(con.execute("SELECT COUNT(*) FROM cockpit_messages WHERE recipient_name=? COLLATE NOCASE AND sender_role='admin' "
                               "AND read_by_location_at IS NULL AND unternehmen_id=?", (name, H["unternehmen"]())).fetchone()[0])
    finally:
        con.close()


def _oeffnen(name):
    """Markiert die Nachrichten als gelesen und gibt den ganzen Verlauf der Person zurück."""
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE cockpit_messages SET read_by_location_at=? WHERE recipient_name=? COLLATE NOCASE AND sender_role='admin' "
                        "AND read_by_location_at IS NULL AND unternehmen_id=?", (H["zeit"](), name, H["unternehmen"]()))
        return [dict(z) for z in con.execute("SELECT * FROM cockpit_messages WHERE recipient_name=? COLLATE NOCASE AND unternehmen_id=? ORDER BY id",
                                             (name, H["unternehmen"]())).fetchall()]
    finally:
        con.close()


def _antwort_ort(name, ort):
    """Die Antwort gehört in das Gespräch, in dem die Verwaltung zuletzt geschrieben hat; sonst an den Standort des Geräts."""
    con = _con()
    try:
        z = con.execute("SELECT location_id FROM cockpit_messages WHERE recipient_name=? COLLATE NOCASE AND sender_role='admin' AND unternehmen_id=? "
                        "ORDER BY id DESC LIMIT 1", (name, H["unternehmen"]())).fetchone()
    finally:
        con.close()
    return z["location_id"] if z and H["find_location"](z["location_id"]) else ort[0]


def pin_seite(ort, meldung="", fehler="", entwurf=""):
    """Nur die PIN-Eingabe: keine Namen, keine Inhalte."""
    m = f'<p class="success">{esc(meldung)}</p>' if meldung else ""
    f = f'<p class="error">{esc(fehler)}</p>' if fehler else ""
    e = f'<input type="hidden" name="entwurf" value="{esc(entwurf)}">' if entwurf else ""
    return (f'<section class="box"><h2>Nachrichten – {esc(ort[1])}</h2>{m}{f}<form method="post" action="/messages/open" class="zeit-pin">{e}'
            '<label>Persönliche PIN<input class="pin-eingabe" name="pin" type="password" inputmode="numeric" autocomplete="off" autofocus required></label>'
            '<button class="button primary">Weiter</button></form><p class="muted">Nach der PIN sehen Sie nur Ihre eigenen Nachrichten.</p></section>')


def _chat_seite(ort, mid, meldung="", fehler="", entwurf=""):
    p = H["mitarbeiter"].nach_id(mid)
    if not p:
        return pin_seite(ort, fehler="Bitte die PIN neu eingeben.")
    zeilen = "".join(
        f'<article class="chat-message {"own" if n["sender_role"] == "location" else "other"}"><strong>{esc("Verwaltung" if n["sender_role"] == "admin" else p["name"])}</strong>'
        f'<p>{esc(n["message"])}</p><span>{esc(n["created_at"])}</span></article>' for n in _oeffnen(p["name"]))
    sitz = H["sitzung_zeichen"](mid, ort[0], int(time.time()) + SITZUNG_SEKUNDEN)
    m = f'<p class="success">{esc(meldung)}</p>' if meldung else ""
    f = f'<p class="error">{esc(fehler)}</p>' if fehler else ""
    return (f'<section class="box message-chat" id="messageChat" data-ruhe-ziel="/messages/select" data-ruhe-sekunden="{RUHE_SEKUNDEN}">'
            f'<div class="section-head"><h2>Nachrichten für {esc(p["name"])}</h2><a class="button" href="/messages/select">Fertig – nächste Person</a></div>{m}{f}'
            f'<div class="chat-list">{zeilen or "<p class=muted>Noch keine Nachrichten.</p>"}</div>'
            f'<form method="post" action="/messages/send" class="message-compose" data-ohne-schutz><input type="hidden" name="sitzung" value="{esc(sitz)}">'
            f'<input type="hidden" name="vorgang" value="{H["vorgang"]()}">'
            f'<label>Nachricht an die Verwaltung<textarea name="message" rows="4" maxlength="{MAX_ZEICHEN}" required placeholder="Nachricht schreiben">{esc(entwurf)}</textarea></label>'
            '<button class="button primary">Senden</button></form></section>')


def hinweisfenster(name, sitzung):
    """Fenster nach dem Einstempeln, wenn ungelesene Nachrichten vorliegen – sonst leer. Zeigt bewusst keinen Inhalt."""
    zahl = ungelesen(name)
    if not zahl:
        return ""
    text = "eine ungelesene Nachricht" if zahl == 1 else f"{zahl} ungelesene Nachrichten"
    return ('<div class="task-complete-modal nachricht-hinweis" role="dialog" aria-modal="true" aria-labelledby="nachrichtHinweisTitel"><div class="task-complete-card">'
            f'<h2 id="nachrichtHinweisTitel">Neue Nachricht für Sie</h2><p>{esc(name)}, für Sie {"liegt" if zahl == 1 else "liegen"} {text} aus der Verwaltung vor.</p>'
            f'<div class="table-actions"><button class="button" type="button" data-fenster-zu>Später</button>'
            f'<form method="post" action="/messages/open"><input type="hidden" name="sitzung" value="{esc(sitzung)}"><button class="button primary">Jetzt lesen</button></form></div></div></div>')


def _schon_gesendet(vorgang):
    jetzt = time.time()
    with _SPERRE:
        for k in [k for k, t in _GESENDET.items() if t < jetzt - 3600]:
            del _GESENDET[k]
        if not vorgang or vorgang in _GESENDET:
            return bool(vorgang)
        _GESENDET[vorgang] = jetzt
        return False


def post(ort, pfad, form):
    """-> HTML-Körper (nie eine Weiterleitung, damit weder PIN noch Name in einer Adresse stehen)."""
    if pfad == "/messages/open" and not _w(form, "sitzung"):
        person, fehler, _ = H["pin_zuordnen"](_w(form, "pin"), ort[0])
        if not person:
            return pin_seite(ort, fehler=fehler, entwurf=_w(form, "entwurf"))
        return _chat_seite(ort, person["id"], entwurf=_w(form, "entwurf"))
    mid = H["sitzung_pruefen"](_w(form, "sitzung"), ort[0])
    text = _w(form, "message")
    if not mid:
        return pin_seite(ort, fehler="Die Zeit ist abgelaufen. Bitte die PIN neu eingeben."
                         + (" Ihr Text bleibt erhalten." if text else ""), entwurf=text)
    if pfad == "/messages/open":
        return _chat_seite(ort, mid)
    person = H["mitarbeiter"].nach_id(mid)
    if not person:
        return pin_seite(ort, fehler="Bitte die PIN neu eingeben.")
    if not text:
        return _chat_seite(ort, mid, fehler="Bitte eine Nachricht eingeben.")
    if not _schon_gesendet(_w(form, "vorgang")):
        H["senden"](_antwort_ort(person["name"], ort), person["name"], "location", ort[1], text)
    return _chat_seite(ort, mid, meldung="Nachricht wurde gesendet.")
