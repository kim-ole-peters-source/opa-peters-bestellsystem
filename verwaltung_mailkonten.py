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


def _auswahl(zweck, konten, gewaehlt, leer_text=""):
    """Auswahlfeld mit den Adressen der Konten. ``leer_text``: zusätzliche erste Wahl (z. B. „nicht abholen“)."""
    opt = (f'<option value="">{esc(leer_text)}</option>' if leer_text else "") + "".join(
        f'<option value="{esc(n)}"{" selected" if n == gewaehlt else ""}>{esc(a or n)}</option>' for n, a in konten)
    return f'<select name="{esc(zweck)}" aria-label="Konto">{opt}</select>'


def seite(h, query):
    uid = int(H["unternehmen"]())
    konten, lesefehler = mb.konten_uebersicht()
    namen = {n for n, _ in konten}
    gespeichert = mb.zuordnung(uid)
    empfaenger = H["an_lesen"]()
    server = H["server_absender"]()
    # Konto mit derselben Adresse wie der bisherige Server-Versand: dann braucht es keine eigene Wahl „wie bisher“
    server_konto = next((n for n, a in konten if server and a.lower() == server.lower()), "")
    teile = []

    # 1. Die Konten
    if lesefehler:
        teile.append(f'<div class="vw-meldung fehler">Die Kontendatei kann nicht gelesen werden: {esc(lesefehler)}</div>')
    liste = " · ".join(f"<b>{esc(a or n)}</b>" for n, a in konten) or "noch keins eingerichtet"
    teile.append(f'<section class="vw-karte"><p>Ihre Konten: {liste}</p>'
                 '<p class="vw-klein muted">Konto hinzufügen oder Passwort ändern: auf dem Server '
                 '<code>sudo bash /opt/opa-peters/app/mailkonten_einrichten.sh</code> – Passwörter nie auf dieser Seite.</p></section>')
    if not konten:
        return (H["admin_kopf"]("Mailkonten", "Welche Mail über welches Konto läuft", "")
                + H["admin_meldungen"](_p(query, "msg"), _p(query, "error")) + "".join(teile))

    def gewaehlt(zweck):
        if zweck in gespeichert:
            return gespeichert[zweck] if gespeichert[zweck] in namen else ""
        if zweck == "rechnungen_abruf":
            return ""                    # sonst stünde dasselbe (erste) Postfach doppelt da
        name = mb.konto_fuer(zweck, uid)
        if name in namen:
            return name
        return server_konto              # Server-Mail, noch nichts gespeichert: das Konto mit der bisherigen Absenderadresse

    def von(zweck):
        wahl = gewaehlt(zweck)
        leer = ""
        if zweck in mb.SERVER_VERSAND and not wahl and not server_konto:
            leer = f"wie bisher ({server})" if server else "wie bisher (nicht eingerichtet)"
        elif zweck == "kunden_senden" and not wahl:
            leer = "– bitte wählen –"
        return _auswahl(zweck, konten, wahl, leer)

    def zeile(titel, wann, feld1, feld2, name1, name2):
        return (f'<div class="mk-zeile"><div class="mk-name"><b>{esc(titel)}</b><span>{esc(wann)}</span></div>'
                f'<div><span class="mk-feldname">{name1}</span>{feld1}</div><div><span class="mk-feldname">{name2}</span>{feld2}</div></div>')

    # 2. Ausgehend
    zeilen = ['<div class="mk-zeile mk-kopf"><div>Mail</div><div>Von</div><div>An</div></div>']
    for zweck, titel, wann, fest in mb.AUSGANG:
        if zweck in mb.INAKTIVE_KUNDENZWECKE:
            continue
        if fest:
            an = f'<span class="mk-fest">{esc(fest)}</span>'
        else:
            an = (f'<input type="email" name="an_{esc(zweck)}" aria-label="An" value="{esc(empfaenger.get(zweck, ""))}" '
                  f'placeholder="{"wie Zeiten-Export" if zweck == "bh_erinnerung" else "name@opapeters.de"}">')
        zeilen.append(zeile(titel, wann, von(zweck), an, "Von", "An"))
    teile.append('<section class="vw-karte"><h2>Verschicken</h2><div class="mk-liste">' + "".join(zeilen) + '</div></section>')

    # 3. Eingehend
    zeilen = ['<div class="mk-zeile mk-kopf"><div>Mails</div><div>Abholen aus</div><div></div></div>']
    for zweck, titel, wann in mb.EINGANG:
        if zweck in mb.INAKTIVE_KUNDENZWECKE:
            continue
        zeilen.append(zeile(titel, wann, _auswahl(zweck, konten, gewaehlt(zweck), "– nicht abholen –"), "", "Abholen aus", ""))
    st = mb.AUTOMATIK
    auto = (f'Zuletzt abgerufen: {esc(st["letzter_lauf"][:16])} – {esc(st["meldung"])}' if st.get("letzter_lauf")
            else ("Automatischer Abruf ist ausgeschaltet." if not st.get("minuten") else esc(st.get("meldung", ""))))
    teile.append('<section class="vw-karte"><h2>Abholen</h2><div class="mk-liste">' + "".join(zeilen) + '</div>'
                 f'<p class="vw-klein{" fehler" if st.get("fehler") else " muted"}">{auto}</p>'
                 '<p class="vw-klein muted">Kundenmails werden nicht mehr abgerufen. Belege für die Buchhaltung: '
                 '<a href="/admin/buchhaltung/einstellungen">Buchhaltung → Postfächer</a>.</p></section>')

    return (H["admin_kopf"]("Mailkonten", "Welche Mail über welches Konto läuft", "")
            + H["admin_meldungen"](_p(query, "msg"), _p(query, "error"))
            + f'<form method="post" action="{AKTION}">' + "".join(teile)
            + '<div class="vw-dialog-fuss"><button class="button primary" type="submit">Speichern</button></div></form>')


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
