#!/usr/bin/env python3
"""Verwaltungsseite „Mailkonten“: welches Konto aus der Kontendatei (OP_MAIL_KONTEN_DATEI) wofür benutzt wird – Kundenmails abholen,
Antworten senden, Lieferantenrechnungen abholen – je Unternehmen. Zeigt außerdem den automatischen Abruf und wo die übrigen Mails
eingestellt werden. Zugangsdaten werden hier weder angezeigt noch gespeichert; sie bleiben in der geschützten Datei auf dem Server.
Recht: einstellungen.verwalten (zentral in zugriffsstandorte.ALTSEITEN_RECHTE)."""
import html
import os

import mailbasis as mb

H = {}
SEITE = "/admin/mailkonten"
AKTION = "/admin/mailkonten/speichern"


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def _p(query, name):
    return (query.get(name, [""])[0] or "").strip()


def _auswahl(zweck, konten, gewaehlt):
    opt = '<option value="">– nicht benutzen –</option>' + "".join(
        f'<option value="{esc(n)}"{" selected" if n == gewaehlt else ""}>{esc(n)}{(" – " + esc(a)) if a else ""}</option>' for n, a in konten)
    return f'<select name="{esc(zweck)}" id="mk_{esc(zweck)}">{opt}</select>'


def seite(h, query):
    uid = int(H["unternehmen"]())
    konten, lesefehler = mb.konten_uebersicht()
    gespeichert = mb.zuordnung(uid)
    teile = []

    # 1. Zuordnung
    if lesefehler:
        teile.append(f'<div class="vw-meldung fehler">Die Kontendatei kann nicht gelesen werden: {esc(lesefehler)}</div>')
    if not konten:
        teile.append('<section class="vw-karte"><h2>Welches Konto wofür</h2><p>Auf dem Server sind noch keine Mailkonten hinterlegt. '
                     'Konten und Passwörter werden aus Sicherheitsgründen nur auf dem Server in der Kontendatei eingetragen '
                     '(Anleitung: <code>docs/ZUGANGSDATEN.md</code>, Abschnitt Z4). Danach erscheinen sie hier zur Auswahl.</p></section>')
    else:
        erstes = konten[0][0]
        hinweis = ("" if gespeichert else
                   f'<p class="vw-meldung">Noch nicht gespeichert: Zurzeit wird für alles das erste Konto „{esc(erstes)}“ benutzt. '
                   'Mit „Speichern“ wird die Auswahl unten fest.</p>')
        zeilen = []
        for zweck, name, text in mb.ZWECKE:
            gewaehlt = gespeichert.get(zweck, "") if gespeichert else erstes
            zeilen.append(f'<div class="vw-feld"><label for="mk_{esc(zweck)}"><b>{esc(name)}</b></label>{_auswahl(zweck, konten, gewaehlt)}'
                          f'<p class="vw-klein muted">{esc(text)}</p></div>')
        teile.append(f'<section class="vw-karte"><h2>Welches Konto wofür</h2>{hinweis}'
                     f'<form method="post" action="{AKTION}">{"".join(zeilen)}'
                     '<p class="vw-klein muted">Kundenmails und Lieferantenrechnungen brauchen getrennte Postfächer, '
                     'weil jede Mail nur an einer Stelle landet.</p>'
                     '<button class="button primary" type="submit">Speichern</button></form></section>')

        tab = "".join(f"<tr><td>{esc(n)}</td><td>{esc(a)}</td></tr>" for n, a in konten)
        teile.append('<section class="vw-karte"><h2>Konten auf dem Server</h2>'
                     f'<table class="vw-tabelle"><thead><tr><th>Name</th><th>Adresse</th></tr></thead><tbody>{tab}</tbody></table>'
                     '<p class="vw-klein muted">Ein weiteres Konto oder ein neues Passwort wird nur auf dem Server in der Kontendatei eingetragen, '
                     'nie hier (Anleitung: <code>docs/ZUGANGSDATEN.md</code>, Abschnitt Z4).</p></section>')

    # 2. Automatischer Abruf
    st = mb.AUTOMATIK
    if not st.get("minuten"):
        auto = "Der automatische Abruf ist ausgeschaltet."
    else:
        auto = f"Die zugeordneten Postfächer werden alle {int(st['minuten'])} Minuten automatisch abgerufen. Dabei wird nie etwas gesendet."
    zuletzt = (f'<p class="vw-klein{" fehler" if st.get("fehler") else " muted"}">Zuletzt: {esc(st["letzter_lauf"][:16])} – {esc(st["meldung"])}</p>'
               if st.get("letzter_lauf") else f'<p class="vw-klein muted">{esc(st.get("meldung", ""))}</p>')
    teile.append(f'<section class="vw-karte"><h2>Automatischer Abruf</h2><p>{esc(auto)}</p>{zuletzt}</section>')

    # 3. Übrige Mails
    absender = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or ""
    teile.append('<section class="vw-karte"><h2>Weitere Mails</h2><ul>'
                 '<li><b>Benachrichtigungen und Tagesmail</b> werden '
                 + (f'von <b>{esc(absender)}</b> gesendet' if absender else 'gesendet, sobald der Versand eingerichtet ist')
                 + ' (eingerichtet auf dem Server mit <code>mail_einrichten.sh</code>). '
                 'An wen sie gehen, stellen Sie unter <a href="/admin/settings">Einstellungen</a> ein.</li>'
                 '<li><b>Belege für die Buchhaltung</b> (Postfächer, aus denen Belege geholt werden) stellen Sie unter '
                 '<a href="/admin/buchhaltung/einstellungen">Buchhaltung → Postfächer und Belegquellen</a> ein.</li></ul></section>')

    return (H["admin_kopf"]("Mailkonten", "Welches Konto wofür benutzt wird", "")
            + H["admin_meldungen"](_p(query, "msg"), _p(query, "error")) + "".join(teile))


def aktion(h, form, wer):
    """-> (Ziel, Meldung, Fehler). Rechte und CSRF prüft der Verteiler vorher."""
    werte = {zweck: str(h.form_value(form, zweck) or "") for zweck, _, _ in mb.ZWECKE}
    try:
        return SEITE, mb.zuordnung_speichern(H["unternehmen"](), werte, wer), ""
    except mb.Fehler as fehler:
        return SEITE, "", str(fehler)
