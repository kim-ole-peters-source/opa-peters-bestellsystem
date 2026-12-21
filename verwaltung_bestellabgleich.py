"""Seite „Bestellungen abgleichen“ (/admin/kundenbestellungen/abgleich).

Zeitraum wählen, Bestellarten wählen, starten. Der Abgleich läuft nebenher;
die Seite zeigt den Fortschritt und danach das Ergebnis: neu übernommen,
bereits vorhanden, fehlgeschlagen, Zeitpunkt der letzten erfolgreichen
Synchronisierung. Es werden nur fehlende Vorgänge angelegt.
"""
import html
import json
from datetime import datetime, timedelta

import bestellabgleich as abg


def esc(wert):
    return html.escape(str(wert if wert is not None else ""))


def _datum(text):
    try:
        return datetime.strptime(str(text or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _lesbar(zeit):
    if not zeit:
        return "noch nie"
    try:
        return datetime.strptime(zeit[:19], "%Y-%m-%d %H:%M:%S").strftime("%d.%m.%Y, %H:%M Uhr")
    except ValueError:
        return zeit


def _arten_auswahl(zustand):
    """Feste Bestellarten plus alles, was die Webseite zusätzlich meldet (künftige Bestellarten)."""
    arten = list(abg.ARTEN)
    try:
        for a in json.loads(zustand.get("webseite_arten") or "[]"):
            schluessel = str((a or {}).get("schluessel") or "").strip()
            if schluessel and schluessel not in dict(arten):
                arten.append((schluessel, str(a.get("name") or schluessel)))
    except (ValueError, TypeError, AttributeError):
        pass
    return arten


def starten(form_value, wer):
    """-> (ok, lauf_id oder Fehlermeldung)"""
    von, bis = _datum(form_value("von")), _datum(form_value("bis"))
    if not von or not bis:
        return False, "Bitte einen Zeitraum mit Anfangs- und Enddatum wählen."
    if von > bis:
        return False, "Das Anfangsdatum liegt nach dem Enddatum."
    if (bis - von).days > 400:
        return False, "Bitte höchstens ein Jahr auf einmal abgleichen."
    gueltig = {k for k, _ in _arten_auswahl(abg.zustand())}
    arten = [a for a in (form_value("arten") or "").split(",") if a in gueltig]
    for k in gueltig:
        if form_value("art_" + k) == "1":
            arten.append(k)
    if not abg.eingerichtet():
        return False, "Der Abgleich ist auf diesem Server nicht eingerichtet (Schlüssel der Webseite fehlt)."
    try:
        return True, abg.im_hintergrund_starten(von.isoformat(), bis.isoformat(), sorted(set(arten)), wer)
    except abg.AbgleichFehler as f:
        return False, str(f)


def _kachel(zahl, text, art=""):
    return f'<div class="kb-kachel {art}"><strong>{esc(zahl)}</strong><span>{esc(text)}</span></div>'


def _ergebnis(lauf):
    if not lauf:
        return ""
    laeuft = lauf["status"] == "laeuft"
    titel = {"laeuft": "Abgleich läuft …", "erfolgreich": "Abgleich abgeschlossen", "teilweise": "Abgleich abgeschlossen – mit Fehlern",
             "fehlgeschlagen": "Abgleich nicht möglich"}.get(lauf["status"], lauf["status"])
    klasse = {"erfolgreich": "erfolg", "teilweise": "warnung", "fehlgeschlagen": "fehler"}.get(lauf["status"], "")
    zeitraum = f"{_lesbar(lauf['von'] + ' 00:00:00')[:10]} bis {_lesbar(lauf['bis'] + ' 00:00:00')[:10]}" if lauf.get("von") else "unbestätigte Sendungen"
    fehler = ""
    try:
        liste = json.loads(lauf.get("fehlerliste") or "[]")
    except ValueError:
        liste = []
    if liste:
        fehler = ("<details><summary>Fehlgeschlagene Übertragungen anzeigen</summary><ul>"
                  + "".join(f"<li>{esc(f.get('nummer'))} ({esc(f.get('quelle'))}): {esc(f.get('grund'))}</li>" for f in liste)
                  + "</ul><p class='vw-hinweis'>Fehlgeschlagene Übertragungen werden beim nächsten automatischen Abgleich erneut versucht.</p></details>")
    nachladen = '<meta http-equiv="refresh" content="3">' if laeuft else ""
    return f"""{nachladen}
    <section class="vw-karte kb-abgleich-ergebnis {klasse}">
      <h3>{esc(titel)}</h3>
      <p>Zeitraum: {esc(zeitraum)} · gestartet {esc(_lesbar(lauf['gestartet_am']))}</p>
      <div class="kb-kacheln">
        {_kachel(lauf['neu'], 'neu übernommen', 'gut')}
        {_kachel(lauf['vorhanden'], 'bereits vorhanden')}
        {_kachel(lauf['fehlgeschlagen'], 'fehlgeschlagen', 'warn' if lauf['fehlgeschlagen'] else '')}
        {_kachel(lauf['geloescht'], 'bewusst gelöscht, nicht neu angelegt')}
      </div>
      {f"<p class='vw-meldung {klasse}'>{esc(lauf['meldung'])}</p>" if lauf.get('meldung') else ''}
      {fehler}
    </section>"""


def seite(query_text, admin_kopf, admin_meldungen):
    zustand = abg.zustand()
    lauf = None
    try:
        lauf_id = int(query_text("lauf") or 0)
    except ValueError:
        lauf_id = 0
    if lauf_id:
        lauf = abg.lauf(lauf_id)
    heute = abg.jetzt().date()
    von = query_text("von") or (heute - timedelta(days=7)).isoformat()
    bis = query_text("bis") or heute.isoformat()
    arten = _arten_auswahl(zustand)
    auswahl = "".join(
        f'<label class="kb-art-wahl"><input type="checkbox" name="art_{esc(k)}" value="1" checked> {esc(n)}</label>' for k, n in arten)
    if not zustand["eingerichtet"]:
        einrichtung = ("<div class='vw-meldung fehler'>Der Abgleich ist auf diesem Server noch nicht eingerichtet: "
                       "der gemeinsame Schlüssel mit der Webseite (WEBSHOP_SECRET) fehlt. Siehe Anleitung in docs/BESTELLABGLEICH.md.</div>")
    else:
        einrichtung = ""
    automatik = (f"alle {zustand['automatik_minuten']} Minuten und nach jedem Neustart" if zustand["automatik_minuten"] > 0
                 else "ausgeschaltet (nur nach einem Neustart)")
    warten = ""
    if zustand.get("letzter_fehler"):
        warten = (f"<p class='vw-meldung warnung'>Letzter automatischer Versuch fehlgeschlagen: {esc(zustand['letzter_fehler'])}. "
                  f"Nächster Versuch: {esc(_lesbar(zustand.get('naechster_versuch')))}.</p>")
    puffer = (f"<p class='vw-meldung warnung'>{zustand['puffer']} empfangene Bestellung(en) warten im Zwischenspeicher auf die Übernahme.</p>"
              if zustand["puffer"] else "")
    verlauf = "".join(
        f"<tr><td>{esc(_lesbar(l['gestartet_am']))}</td><td>{esc({'manuell': 'von Hand', 'automatisch': 'automatisch', 'neustart': 'nach Neustart'}.get(l['art'], l['art']))}</td>"
        f"<td>{esc(l['neu'])}</td><td>{esc(l['vorhanden'])}</td><td>{esc(l['fehlgeschlagen'])}</td>"
        f"<td>{esc({'erfolgreich': 'erfolgreich', 'teilweise': 'mit Fehlern', 'fehlgeschlagen': 'nicht möglich', 'laeuft': 'läuft', 'abgebrochen': 'unterbrochen'}.get(l['status'], l['status']))}</td></tr>"
        for l in abg.laeufe(grenze=10))
    return f"""
    {admin_meldungen(query_text('msg'), query_text('error'))}
    {admin_kopf('Bestellungen abgleichen', 'Fehlende Bestellungen von opapeters.de nachladen', '<a class="button" href="/admin/kundenbestellungen">Zurück zu den Bestellungen</a>')}
    {einrichtung}
    {_ergebnis(lauf)}
    <section class="vw-karte">
      <h3>Stand der Synchronisierung</h3>
      <p><strong>Letzte erfolgreiche Synchronisierung:</strong> {esc(_lesbar(zustand.get('letzte_erfolgreiche')))}</p>
      <p>Automatischer Abgleich: {esc(automatik)}.</p>
      {warten}{puffer}
    </section>
    <section class="vw-karte">
      <h3>Zeitraum abgleichen</h3>
      <p>Es werden nur Bestellungen angelegt, die hier fehlen. Vorhandene und bearbeitete Bestellungen bleiben unverändert,
         bewusst gelöschte werden nicht neu angelegt, und es geht keine Mail an Kunden.</p>
      <form method="post" action="/admin/kundenbestellungen/abgleich" class="kb-abgleich-form">
        <label>Bestellt von <input type="date" name="von" value="{esc(von)}" required></label>
        <label>bis <input type="date" name="bis" value="{esc(bis)}" required></label>
        <fieldset><legend>Bestellarten</legend>{auswahl}</fieldset>
        <button class="button primary" type="submit"{' disabled' if zustand['laeuft'] else ''}>Bestellungen abgleichen</button>
      </form>
    </section>
    <section class="vw-karte">
      <h3>Letzte Abgleiche</h3>
      <div class="tabelle-scroll"><table class="vw-tabelle">
        <thead><tr><th>Zeitpunkt</th><th>Art</th><th>Neu</th><th>Vorhanden</th><th>Fehlgeschlagen</th><th>Ergebnis</th></tr></thead>
        <tbody>{verlauf or '<tr><td colspan="6">Noch kein Abgleich.</td></tr>'}</tbody>
      </table></div>
    </section>"""
