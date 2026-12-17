#!/usr/bin/env python3
"""Verwaltungsseite „Mailkonten“: jede Mail, die das Programm verschickt, mit „Von“ (welches Konto) und „An“ (wohin), dazu die
Postfächer, aus denen Mails abgeholt werden. Je Unternehmen gespeichert in ``mail_zuordnung`` (nur Kontennamen); die Empfänger
stehen an ihren bisherigen Stellen (Einstellungen bzw. Buchhaltung) und werden hier nur bearbeitet – keine zweite Datenhaltung.
Zugangsdaten werden weder angezeigt noch gespeichert; sie bleiben in der geschützten Datei auf dem Server.
Recht: einstellungen.verwalten (zentral in zugriffsstandorte.ALTSEITEN_RECHTE)."""
import html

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


def _auswahl(zweck, konten, gewaehlt, leer_text):
    opt = f'<option value="">{esc(leer_text)}</option>' + "".join(
        f'<option value="{esc(n)}"{" selected" if n == gewaehlt else ""}>{esc(a or n)}{(" (" + esc(n) + ")") if a and a != n else ""}</option>'
        for n, a in konten)
    return f'<select name="{esc(zweck)}" id="mk_{esc(zweck)}">{opt}</select>'


def _zeile(titel, text, von, an):
    return (f'<div class="vw-box"><h3>{esc(titel)}</h3><p class="vw-klein muted">{esc(text)}</p>'
            f'<div class="vw-zwei"><div>{von}</div><div>{an}</div></div></div>')


def seite(h, query):
    uid = int(H["unternehmen"]())
    konten, lesefehler = mb.konten_uebersicht()
    namen = {n for n, _ in konten}
    gespeichert = mb.zuordnung(uid)
    empfaenger = H["an_lesen"]()
    server = H["server_absender"]()
    server_text = f"Server-Versand – {server}" if server else "Server-Versand (nicht eingerichtet)"
    teile = []
    if lesefehler:
        teile.append(f'<div class="vw-meldung fehler">Die Kontendatei kann nicht gelesen werden: {esc(lesefehler)}</div>')
    if not gespeichert:
        teile.append('<p class="vw-meldung">Noch nicht gespeichert: Alles läuft wie bisher. Mit „Speichern“ wird die Auswahl unten fest.</p>')

    def gewaehlt(zweck):
        name = mb.konto_fuer(zweck, uid) if konten else None
        return name if name in namen else ""

    def von_feld(zweck):
        leer = "– nicht benutzen –" if zweck in mb.ALTE_ZWECKE else server_text
        hinweis = ""
        if gespeichert.get(zweck) and gespeichert.get(zweck) not in namen:
            hinweis = f'<p class="vw-klein fehler">Das gespeicherte Konto „{esc(gespeichert[zweck])}“ steht nicht mehr in der Kontendatei.</p>'
        return f'<label for="mk_{esc(zweck)}">Von</label>{_auswahl(zweck, konten, gewaehlt(zweck), leer)}{hinweis}'

    # Ausgehende Mails
    zeilen = []
    for zweck, titel, text, fest in mb.AUSGANG:
        if fest:
            an = f'<label>An</label><p>{esc(fest)}</p>'
        else:
            an = (f'<label for="an_{esc(zweck)}">An</label><input type="email" name="an_{esc(zweck)}" id="an_{esc(zweck)}" '
                  f'value="{esc(empfaenger.get(zweck, ""))}" placeholder="name@opapeters.de">')
            if zweck == "bh_erinnerung":
                an += '<p class="vw-klein muted">Leer = an die Adresse des Zeiten-Exports.</p>'
            if zweck == "tagesmail":
                an += '<p class="vw-klein muted">Leer = es geht keine Tageszusammenfassung hinaus.</p>'
        zeilen.append(_zeile(titel, text, von_feld(zweck), an))
    teile.append('<section class="vw-karte"><h2>Mails, die das Programm verschickt</h2>' + "".join(zeilen) + '</section>')

    # Eingehende Mails
    zeilen = [_zeile(titel, text, f'<label for="mk_{esc(zweck)}">Abholen aus</label>'
                     f'{_auswahl(zweck, konten, gewaehlt(zweck), "– nicht abholen –")}', "")
              for zweck, titel, text in mb.EINGANG]
    teile.append('<section class="vw-karte"><h2>Mails, die das Programm abholt</h2>' + "".join(zeilen)
                 + '<p class="vw-klein muted">Kundenmails und Lieferantenrechnungen brauchen getrennte Postfächer, weil jede Mail nur an einer Stelle landet. '
                 'Belege für die Buchhaltung holt das Programm aus eigenen Postfächern: '
                 '<a href="/admin/buchhaltung/einstellungen">Buchhaltung → Postfächer und Belegquellen</a>.</p></section>')

    formular = (f'<form method="post" action="{AKTION}">' + "".join(teile)
                + '<div class="vw-dialog-fuss"><button class="button primary" type="submit">Speichern</button></div></form>')

    # Konten und automatischer Abruf
    tab = "".join(f"<tr><td>{esc(a)}</td><td>{esc(n)}</td></tr>" for n, a in konten) or \
        '<tr><td colspan="2">Noch keine Konten auf dem Server hinterlegt.</td></tr>'
    unten = ('<section class="vw-karte"><h2>Konten auf dem Server</h2>'
             f'<table class="vw-tabelle"><thead><tr><th>Adresse</th><th>Name in der Kontendatei</th></tr></thead><tbody>{tab}</tbody></table>'
             f'<p class="vw-klein muted">Dazu kommt der Server-Versand{(" (" + esc(server) + ")") if server else ""}. Ein weiteres Konto oder ein neues '
             'Passwort wird nur auf dem Server in der Kontendatei eingetragen, nie hier (Anleitung: <code>docs/ZUGANGSDATEN.md</code>, Abschnitt Z4).</p></section>')
    st = mb.AUTOMATIK
    auto = (f"Die Postfächer werden alle {int(st['minuten'])} Minuten automatisch abgerufen. Dabei wird nie etwas gesendet."
            if st.get("minuten") else "Der automatische Abruf ist ausgeschaltet.")
    zuletzt = (f'<p class="vw-klein{" fehler" if st.get("fehler") else " muted"}">Zuletzt: {esc(st["letzter_lauf"][:16])} – {esc(st["meldung"])}</p>'
               if st.get("letzter_lauf") else f'<p class="vw-klein muted">{esc(st.get("meldung", ""))}</p>')
    unten += f'<section class="vw-karte"><h2>Automatischer Abruf</h2><p>{esc(auto)}</p>{zuletzt}</section>'

    return (H["admin_kopf"]("Mailkonten", "Welche Mail von welchem Konto an wen geht", "")
            + H["admin_meldungen"](_p(query, "msg"), _p(query, "error")) + formular + unten)


def aktion(h, form, wer):
    """-> (Ziel, Meldung, Fehler). Rechte und CSRF prüft der Verteiler vorher."""
    werte = {zweck: str(h.form_value(form, zweck) or "") for zweck, _, _ in mb.ZWECKE}
    an = {zweck: str(h.form_value(form, "an_" + zweck) or "").strip() for zweck, _, _, fest in mb.AUSGANG if not fest}
    for zweck, adresse in an.items():
        if adresse and not H["email_ok"](adresse):
            return SEITE, "", f"Die Adresse für „{mb.ZWECK_NAMEN[zweck]}“ sieht unvollständig aus: {adresse}"
    try:
        text = mb.zuordnung_speichern(H["unternehmen"](), werte, wer)
    except mb.Fehler as fehler:
        return SEITE, "", str(fehler)
    H["an_speichern"](an, wer)
    return SEITE, text, ""
