#!/usr/bin/env python3
"""Verwaltungsseiten aus AP02: Unternehmen, Benutzer, Geräte, Sitzungen,
Datensicherung und Änderungsprotokoll.

Liegt bewusst in einer eigenen Datei. ``app.py`` ist mit über 12.000 Zeilen
schon zu groß; neue Bereiche wachsen ab AP02 daneben (siehe
``docs/ARCHITEKTUR.md``, Abschnitt 16.3).

Die Seiten werden über ``init()`` mit den Bausteinen aus ``app.py``
versorgt – Seitenrahmen, Maskierung, Seitenkopf. So gibt es keine
gegenseitige Abhängigkeit zwischen den Dateien.
"""

import json
import os
from datetime import datetime

import mandanten as mand
import sicherheit as sich
import sicherung as sic
import sammelbearbeitung as sb

H = {}

# Bei sensiblen Vorgängen wird das eigene Passwort erneut verlangt (AP02-15).
BESTAETIGUNG = (
    '<input type="password" name="bestaetigung" placeholder="eigenes Passwort" '
    'required autocomplete="current-password">'
)


def init(helfer):
    H.update(helfer)


def esc(wert):
    return H["esc"](wert)


def _zeit(text):
    if not text:
        return "–"
    try:
        return datetime.fromisoformat(text).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return esc(text)


def _groesse(bytes_zahl):
    zahl = float(bytes_zahl or 0)
    for einheit in ("B", "KB", "MB", "GB"):
        if zahl < 1024 or einheit == "GB":
            return f"{zahl:.0f} {einheit}" if einheit == "B" else f"{zahl:.1f} {einheit}"
        zahl /= 1024
    return f"{zahl:.1f} GB"


REITER = [
    ("sicherung", "Datensicherung", "/admin/sicherung"),
    ("benutzer", "Benutzer", "/admin/benutzer"),
    ("geraete", "Geräte", "/admin/geraete"),
    ("sitzungen", "Sitzungen", "/admin/sitzungen"),
    ("unternehmen", "Unternehmen", "/admin/unternehmen"),
    ("protokoll", "Protokoll", "/admin/protokoll"),
]


def kopf(titel, unter="", aktionen="", aktiv=""):
    return H["admin_kopf"](titel, unter, aktionen, reiter=REITER, aktiv=aktiv)


def meldungen(query):
    msg = (query.get("msg", [""])[0] or "").strip()
    fehler = (query.get("error", [""])[0] or "").strip()
    teile = []
    if msg:
        teile.append(f'<div class="success box narrow">{esc(msg)}</div>')
    if fehler:
        teile.append(f'<div class="error box narrow">{esc(fehler)}</div>')
    return "".join(teile)


# ================================================================ Datensicherung

def seite_sicherung(handler, query):
    zustand = sic.status()
    eintraege = sic.liste()[:40]
    warnung = ""
    if zustand["verschluesselung_problem"]:
        warnung += (
            '<div class="error box"><b>Es wird derzeit nicht gesichert – '
            f'Verschlüsselung fehlt.</b> {esc(zustand["verschluesselung_problem"])}</div>'
        )
    elif zustand["warnung"]:
        warnung += f'<div class="error box"><b>Achtung:</b> {esc(zustand["warnung"])}</div>'
    # Die externe Sicherung steht für sich – auch wenn die lokale gelang.
    if zustand["extern_status"] == "fehlgeschlagen":
        warnung += (
            '<div class="error box"><b>Externe Sicherung fehlgeschlagen.</b> '
            f'{esc(zustand["extern_warnung"])} Solange das so ist, liegt die Sicherung '
            'nur auf dem Server selbst und überlebt dessen Ausfall nicht.</div>'
        )
    elif zustand["extern_status"] == "nicht_eingerichtet":
        warnung += (
            '<div class="box"><b>Externe Sicherung: noch offen.</b> Es ist kein zweiter '
            'Ort außerhalb des Servers eingerichtet.</div>'
        )

    extern = (
        f'<p>Zweite Ablage: <code>{esc(zustand["extern"])}</code> '
        + ("– erreichbar</p>" if zustand["extern_bereit"] else
           "– <b>nicht erreichbar</b></p>")
        if zustand["extern"] else
        '<p class="muted">Es ist noch kein zweiter Ort außerhalb des Servers '
        'eingerichtet. Bei einem Serverausfall wären Daten und Sicherung '
        'gleichzeitig verloren. Einrichten über die Umgebungsvariable '
        '<code>SICHERUNG_EXTERN</code> mit einem Pfad auf ein eingebundenes '
        'Laufwerk. Ein kostenpflichtiger Anbieter ist noch nicht freigegeben.</p>'
    )

    zeilen = []
    for e in eintraege:
        zeichen = "✓" if e.get("erfolg") else "✗"
        klasse = "" if e.get("erfolg") else ' class="bh-fehler"'
        aktionen = ""
        if e.get("erfolg") and e.get("datei"):
            aktionen = (
                f'<form method="post" action="/admin/sicherung/pruefen" class="vw-inline-form">'
                f'<input type="hidden" name="id" value="{esc(e["id"])}">'
                f'<button type="submit">Wiederherstellung prüfen</button></form>'
                f'<form method="post" action="/admin/sicherung/download" class="vw-inline-form">'
                f'<input type="hidden" name="id" value="{esc(e["id"])}">'
                f'<input type="password" name="kennwort" placeholder="Kennwort für die Datei, mind. 12 Zeichen" required minlength="12">'
                f'{BESTAETIGUNG}'
                f'<button type="submit">Verschlüsselt herunterladen</button></form>'
            )
        ext = e.get("extern_status") or ("ok" if e.get("extern") else "nicht_eingerichtet")
        ext_text = {
            "ok": "✓ extern abgelegt",
            "fehlgeschlagen": "✗ EXTERN FEHLGESCHLAGEN: " + str(e.get("extern_fehler") or ""),
            "nicht_eingerichtet": "– noch offen",
            "offen": "– …",
        }.get(ext, "")
        ext_klasse = ' class="bh-fehler"' if ext == "fehlgeschlagen" else ""
        zeilen.append(
            f'<tr{klasse}><td>{zeichen}</td><td>{_zeit(e.get("zeit"))}</td>'
            f'<td>{esc(e.get("art"))}</td><td>{_groesse(e.get("bytes"))}</td>'
            f'<td{ext_klasse}>{esc(ext_text)}</td>'
            f'<td>{esc(e.get("fehler") or "")}</td><td>{aktionen}</td></tr>'
        )

    pruefbericht = ""
    bericht_json = (query.get("bericht", [""])[0] or "").strip()
    if bericht_json:
        try:
            bericht = json.loads(bericht_json)
            punkte = "".join(f"<li>{esc(m)}</li>" for m in bericht.get("meldungen", []))
            zeilen_pruef = "".join(
                f'<tr><td>{"✓" if ok else "✗"}</td><td>{esc(was)}</td>'
                f'<td>{esc(bem)}</td></tr>'
                for was, ok, bem in bericht.get("pruefungen", [])
            )
            tabellen = "".join(
                f"<li>{esc(name)}: " + ", ".join(
                    f"{esc(t)} {z}" for t, z in sorted(stand.items())
                ) + "</li>"
                for name, stand in (bericht.get("datenbanken") or {}).items()
            )
            pruefbericht = (
                f'<section class="box"><h2>Prüfung der Wiederherstellung</h2>'
                f'<p><b>{"Bestanden" if bericht.get("erfolg") else "Nicht bestanden"}</b> · '
                f'{bericht.get("dateien", 0)} Dateien zurückgespielt</p>'
                + (f'<div class="vw-tabelle-rollt"><table>'
                   f'<tr><th></th><th>Geprüft</th><th>Ergebnis</th></tr>'
                   f'{zeilen_pruef}</table></div>' if zeilen_pruef else '')
                + f'<ul>{punkte}</ul>'
                  f'<h3>Gezählte Zeilen je Datenbank</h3><ul>{tabellen}</ul>'
                  f'<p class="vw-klein">Zurückgespielt wurde in ein Prüfverzeichnis. '
                  f'Am laufenden Betrieb hat sich nichts geändert. Der Schlüssel für '
                  f'die Portal-Zugangsdaten ist absichtlich nicht im Paket – wie er '
                  f'nach einem Serverausfall zurückkommt, steht in '
                  f'<code>docs/WIEDERHERSTELLUNG.md</code>.</p></section>'
            )
        except ValueError:
            pass

    zeilen_s = "".join(
        f'<tr><td>{esc(z["name"])}</td><td>{esc(z["beschreibung"])}</td>'
        f'<td>{"<b style=\"color:var(--st-fehler-fg)\">FEHLT – KRITISCH</b>" if z["kritisch"] else ("vorhanden" if z["vorhanden"] else "nicht nötig / noch nicht angelegt")}</td>'
        f'<td>{esc(z["fingerabdruck"])}</td></tr>' for z in zustand.get("schluessel", []))
    schluessel_tabelle = ('<table class="vw-tabelle"><thead><tr><th>Schlüssel</th><th>Wofür</th><th>Zustand</th><th>Fingerabdruck</th></tr></thead>'
                          f'<tbody>{zeilen_s}</tbody></table>') if zeilen_s else ""
    kritisch_box = "".join(f'<div class="error box" role="alert"><b>KRITISCHER WIEDERHERSTELLUNGSFEHLER.</b> {esc(t)}</div>' for t in zustand.get("schluessel_kritisch", []))
    letzte = zustand["letzte"]
    body = f"""
    {kopf("Datensicherung",
          "Beide Datenbanken, Einstellungen, Dokumente und Bilder – konsistent gesichert.",
          aktiv="sicherung")}
    {kritisch_box}
    {meldungen(query)}
    {warnung}
    {pruefbericht}
    <section class="box">
      <h2>Stand</h2>
      <p>Letzte erfolgreiche Sicherung: <b>{_zeit(letzte.get("zeit")) if letzte else "noch keine"}</b>
         {f'({_groesse(letzte.get("bytes"))})' if letzte else ''}</p>
      <p>Erfolgreiche Sicherungen insgesamt: {zustand["anzahl"]}</p>
      <p>Nächster Nachtlauf: {_zeit(sic.naechster_lauf().isoformat())}</p>
      <p>Aufbewahrung: {zustand["behalten_taeglich"]} tägliche und
         {zustand["behalten_monatlich"]} monatliche Stände.
         <span class="vw-klein">Diese Fristen ersetzen keine gesetzlichen
         Belegaufbewahrungsfristen – die Belege selbst bleiben im
         Datenverzeichnis.</span></p>
      {extern}
      <form method="post" action="/admin/sicherung/erzeugen" class="vw-inline-form">
        <button class="primary" type="submit">Jetzt sichern</button>
      </form>
    </section>
    <section class="box">
      <h2>Schlüssel getrennt sichern</h2>
      <p>Diese Schlüssel liegen <b>nicht</b> in den Sicherungspaketen. Sonst brächte ein gestohlenes Paket den Schlüssel
         gleich mit. Hier lassen sie sich zusammen in <b>einer</b> verschlüsselten Datei herunterladen und
         an einem anderen Ort aufbewahren. Ohne sie sind die betroffenen Daten nach einem Serverausfall nicht lesbar.</p>
      {schluessel_tabelle}
      <form method="post" action="/admin/sicherung/schluessel" class="vw-inline-form">
        <input type="password" name="kennwort" placeholder="Kennwort für die Datei, mind. 12 Zeichen" required minlength="12">
        <input type="password" name="bestaetigung" placeholder="eigenes Passwort" required autocomplete="current-password">
        <button type="submit">Schlüssel verschlüsselt herunterladen</button>
      </form>
    </section>
    <section class="box">
      <h2>Verlauf</h2>
      <div class="vw-tabelle-rollt"><table>
        <tr><th></th><th>Zeitpunkt</th><th>Art</th><th>Größe</th><th>Externer Ort</th><th>Fehler</th><th></th></tr>
        {"".join(zeilen) or '<tr><td colspan="7" class="muted">Noch keine Sicherung.</td></tr>'}
      </table></div>
    </section>"""
    return body


# ================================================================ Benutzer

def _standort_formular(person, unternehmen):
    """AP13: Standortzuordnung eines Kontos (Datensatzrechte). Ohne Zuordnung sieht eine Standortleitung keine standortbezogenen Daten."""
    import zugriffsstandorte as zugs
    teile = []
    for u in unternehmen:
        rolle = next((r["rolle"] for r in person["rollen"] if r["unternehmen_id"] == u["id"]), "")
        if not rolle:
            continue
        orte = mand.standorte_von(u["id"])
        gewaehlt = set(zugs.von(person["id"], u["id"]))
        boxen = "".join(
            '<label class="vw-haken-zeile"><input type="checkbox" name="standort_' + esc(o) + '" value="1"' + (" checked" if o in gewaehlt else "") + "> " + esc(o) + "</label>" for o in orte)
        hinweis = ""
        if rolle == "standortleitung" and not gewaehlt:
            hinweis = '<small class="vw-warn">Ohne Standort sieht diese Standortleitung keine standortbezogenen Daten.</small>'
        teile.append(
            '<form method="post" action="/admin/benutzer/standorte" class="vw-inline-form">'
            f'<input type="hidden" name="benutzer_id" value="{person["id"]}"><input type="hidden" name="unternehmen_id" value="{u["id"]}">'
            f'<details><summary>Standorte ({esc(u["name"])}): {esc(", ".join(sorted(gewaehlt)) or "keine Einschränkung")}</summary>'
            f'{boxen}{hinweis}<button type="submit">Standorte speichern</button></details></form>')
    return "".join(teile)


def seite_benutzer(handler, query):
    leute = sich.benutzer_liste()
    unternehmen = mand.liste()
    rollen_wahl = "".join(f'<option value="{k}">{esc(b)}</option>' for k, b in sich.ROLLEN)
    unt_wahl = "".join(
        f'<option value="{u["id"]}">{esc(u["name"])}</option>' for u in unternehmen
    )

    zeilen = []
    for person in leute:
        rollen_text = ", ".join(
            f'{dict(sich.ROLLEN).get(r["rolle"], r["rolle"])} ({mand.name_von(r["unternehmen_id"]) or "?"})'
            for r in person["rollen"]
        ) or "keine Rolle"
        zweiter = "aktiv" if person["totp_aktiv"] else "nicht eingerichtet"
        zeilen.append(f"""
        <tr>
          <td><b>{esc(person["name"] or person["email"])}</b><br><small>{esc(person["email"])}</small></td>
          <td>{esc(rollen_text)}</td>
          <td>{zweiter}<br><small>{sich.codes_offen(person["id"])} Wiederherstellungscodes offen</small></td>
          <td>{_zeit(person["letzte_anmeldung"])}</td>
          <td>{"aktiv" if person["aktiv"] else "abgeschaltet"}</td>
          <td>
            <form method="post" action="/admin/benutzer/rolle" class="vw-inline-form">
              <input type="hidden" name="benutzer_id" value="{person["id"]}">
              <select name="unternehmen_id">{unt_wahl}</select>
              <select name="rolle">{rollen_wahl}</select>
              <button type="submit">Rolle setzen</button>
            </form>
            {_standort_formular(person, unternehmen)}
            <form method="post" action="/admin/benutzer/passwort" class="vw-inline-form">
              <input type="hidden" name="benutzer_id" value="{person["id"]}">
              <input type="password" name="passwort" placeholder="neues Passwort" minlength="10" required>
              <input type="password" name="bestaetigung" placeholder="eigenes Passwort" required autocomplete="current-password">
              <button type="submit">Passwort setzen</button>
            </form>
            <form method="post" action="/admin/benutzer/status" class="vw-inline-form"
                  data-vw-confirm="{esc(person["email"])} wirklich umschalten?">
              <input type="hidden" name="benutzer_id" value="{person["id"]}">
              <input type="hidden" name="aktiv" value="{0 if person["aktiv"] else 1}">
              <input type="password" name="bestaetigung" placeholder="eigenes Passwort" required autocomplete="current-password">
              <button type="submit" class="{"danger" if person["aktiv"] else ""}">
                {"Abschalten" if person["aktiv"] else "Einschalten"}</button>
            </form>
          </td>
        </tr>""")

    hinweis = ""
    if not leute:
        hinweis = (
            '<div class="box"><p><b>Noch kein persönliches Konto.</b> Solange es '
            'keines gibt, läuft die Anmeldung über die gemeinsame Admin-PIN – '
            'dann ist nicht nachvollziehbar, wer etwas geändert hat. Das erste '
            'Konto sollte die Geschäftsführung bekommen.</p></div>'
        )

    body = f"""
    {kopf("Benutzer und Rollen",
          "Persönliche Konten statt einer gemeinsamen PIN. Jede Rolle bekommt nur die Rechte, die sie braucht.",
          aktiv="benutzer")}
    {meldungen(query)}
    {hinweis}
    <section class="box">
      <h2>Neues Konto</h2>
      <form method="post" action="/admin/benutzer/neu">
        <div class="vw-raster">
          <label>Name<input name="name" required></label>
          <label>E-Mail<input type="email" name="email" required></label>
          <label>Passwort<input type="password" name="passwort" minlength="10" required
                 placeholder="mindestens 10 Zeichen"></label>
          <label>Unternehmen<select name="unternehmen_id">{unt_wahl}</select></label>
          <label>Rolle<select name="rolle">{rollen_wahl}</select></label>
        </div>
        <label class="vw-haken"><input type="checkbox" name="muss_wechseln" value="1" checked>
          Beim ersten Anmelden ein eigenes Passwort vergeben lassen</label>
        <button class="primary" type="submit">Konto anlegen</button>
      </form>
    </section>
    <section class="box">
      <h2>Konten</h2>
      <div class="vw-tabelle-rollt"><table>
        <tr><th>Person</th><th>Rolle</th><th>Zweiter Schritt</th><th>Letzte Anmeldung</th><th>Status</th><th></th></tr>
        {"".join(zeilen) or '<tr><td colspan="6" class="muted">Noch keine Konten.</td></tr>'}
      </table></div>
    </section>
    <section class="box">
      <h2>Was die Rollen dürfen</h2>
      <div class="vw-tabelle-rollt"><table>
        <tr><th>Recht</th>{"".join(f"<th>{esc(b)}</th>" for _, b in sich.ROLLEN)}</tr>
        {"".join(
            f"<tr><td>{esc(bez)}</td>" + "".join(
                "<td>" + ("ja" if recht in sich.ROLLEN_RECHTE.get(rolle, set()) else "–") + "</td>"
                for rolle, _ in sich.ROLLEN
            ) + "</tr>"
            for recht, bez in sich.RECHTE
        )}
      </table></div>
      <p class="vw-klein">Einzelne Abweichungen je Person sind möglich und werden
         beim Setzen der Rolle gespeichert.</p>
    </section>"""
    return body


# ================================================================ Zwei-Faktor

def seite_zwei_faktor(handler, query):
    person = handler.angemeldeter_benutzer()
    if not person:
        return f"""
        {kopf("Zweiter Schritt", aktiv="benutzer")}
        <div class="box narrow"><p>Dieser Bereich gilt für ein persönliches
        Konto. Du bist über den Notzugang mit der Admin-PIN angemeldet.</p>
        <p><a class="button" href="/admin/benutzer">Konto anlegen</a></p></div>"""

    codes = (query.get("codes", [""])[0] or "").strip()
    codes_block = ""
    if codes:
        codes_block = (
            '<section class="box"><h2>Wiederherstellungscodes</h2>'
            '<p>Jeder Code gilt einmal. Bitte ausdrucken oder an einem sicheren '
            'Ort speichern – sie werden nicht wieder angezeigt.</p><pre>'
            + esc("\n".join(codes.split(","))) + "</pre></section>"
        )

    if person["totp_aktiv"]:
        inhalt = f"""
        <section class="box">
          <h2>Zweiter Schritt ist aktiv</h2>
          <p>Beim Anmelden wird zusätzlich ein Code aus der Authenticator-App
             gebraucht. Offene Wiederherstellungscodes: {sich.codes_offen(person["id"])}</p>
          <form method="post" action="/admin/zwei-faktor/codes" class="vw-inline-form">
            <button type="submit">Neue Wiederherstellungscodes erzeugen</button>
          </form>
          <form method="post" action="/admin/zwei-faktor/aus" class="vw-inline-form"
                data-vw-confirm="Zweiten Schritt wirklich abschalten?">
            <label>Passwort<input type="password" name="passwort" required></label>
            <button class="danger" type="submit">Abschalten</button>
          </form>
        </section>"""
    else:
        geheim = (query.get("geheim", [""])[0] or "").strip() or sich.totp_geheim_neu()
        adresse = sich.totp_einrichtungs_adresse(geheim, person["email"])
        inhalt = f"""
        <section class="box">
          <h2>Zweiten Schritt einrichten</h2>
          <p>Eine Authenticator-App auf dem Handy öffnen und diesen Schlüssel
             eintragen. Danach einmal den angezeigten Code hier eingeben.</p>
          <p><b>Schlüssel:</b> <code>{esc(" ".join(geheim[i:i+4] for i in range(0, len(geheim), 4)))}</code></p>
          <p class="vw-klein">Wer die App mit einem Link einrichtet, nimmt diese Adresse:<br>
             <code>{esc(adresse)}</code></p>
          <form method="post" action="/admin/zwei-faktor/an">
            <input type="hidden" name="geheim" value="{esc(geheim)}">
            <label>Code aus der App<input name="code" inputmode="numeric" required></label>
            <label>Eigenes Passwort<input type="password" name="passwort" required></label>
            <button class="primary" type="submit">Einschalten</button>
          </form>
        </section>"""

    return f"""
    {kopf("Zweiter Schritt beim Anmelden", f"Konto: {esc(person['email'])}", aktiv="benutzer")}
    {meldungen(query)}
    {codes_block}
    {inhalt}"""


# ================================================================ Geräte

def seite_geraete(handler, query):
    standort_geraete = sich.geraete(art="standort")
    vertraute = sich.geraete(art="vertrauenswuerdig")

    def tabelle(liste, mit_standort):
        zeilen = []
        for g in liste:
            zeilen.append(f"""
            <tr{sb.zeile("geraete", g["id"])}>
              <td><b>{esc(g["name"])}</b><br><small>{esc(g["browser"][:70])}</small></td>
              {f'<td>{esc(g["standort"])}</td>' if mit_standort else ''}
              <td>{_zeit(g["letzte_nutzung"])}</td>
              <td>{"gesperrt" if g["gesperrt"] else "frei"}
                  {f'<br><small>Vertrauen bis {_zeit(g["vertrauen_bis"])}</small>' if g["vertrauen_bis"] else ''}</td>
              <td>
                <form method="post" action="/admin/geraete/sperren" class="vw-inline-form">
                  <input type="hidden" name="id" value="{esc(g["id"])}">
                  <input type="hidden" name="gesperrt" value="{0 if g["gesperrt"] else 1}">
                  <button type="submit" class="{"" if g["gesperrt"] else "danger"}">
                    {"Freigeben" if g["gesperrt"] else "Sperren"}</button>
                </form>
                <form method="post" action="/admin/geraete/loeschen" class="vw-inline-form"
                      data-vw-confirm="Gerät „{esc(g["name"])}“ wirklich entfernen?">
                  <input type="hidden" name="id" value="{esc(g["id"])}">
                  <input type="password" name="bestaetigung" placeholder="eigenes Passwort" required autocomplete="current-password">
                  <button type="submit">Entfernen</button>
                </form>
              </td>
            </tr>""")
        spalten = 5 if mit_standort else 4
        return ('<div class="vw-tabelle-rollt"><table>'
                + f'<tr><th>Gerät</th>{"<th>Standort</th>" if mit_standort else ""}'
                  '<th>Zuletzt benutzt</th><th>Status</th><th></th></tr>'
                + ("".join(zeilen) or f'<tr><td colspan="{spalten}" class="muted">Noch keines.</td></tr>')
                + "</table></div>")

    return f"""
    {kopf("Geräte", "Standort-Tablets und vertrauenswürdige Geräte. Ein gesperrtes Gerät kommt sofort nicht mehr herein.", aktiv="geraete")}
    {meldungen(query)}
    <section class="box"><h2>Standortgeräte</h2>
      <p class="vw-klein">Wird beim ersten Anmelden eines Standorts
         angelegt. Sperren beendet auch die laufende Sitzung – zum Beispiel
         wenn ein Tablet abhandenkommt.</p>
      {tabelle(standort_geraete, True)}</section>
    <section class="box"><h2>Vertrauenswürdige Geräte</h2>
      <p class="vw-klein">Auf diesen Geräten wird beim Anmelden
         {sich.GERAET_VERTRAUEN_TAGE} Tage lang kein zweiter Schritt verlangt.</p>
      {tabelle(vertraute, False)}</section>{sb.leiste(handler, "geraete")}"""


# ================================================================ Sitzungen

def seite_sitzungen(handler, query):
    offene = sich.sitzungen(nur_offene=True)
    eigene = handler.sitzungs_id()
    zeilen = []
    for s in offene:
        wer = "Admin-PIN (Notzugang)"
        if s["benutzer_id"]:
            person = sich.benutzer(s["benutzer_id"])
            wer = esc(person["email"]) if person else f"Benutzer {s['benutzer_id']}"
        elif s["standort"]:
            wer = "Standort " + esc(s["standort"])
        zeilen.append(f"""
        <tr{"" if s["id"] == eigene else sb.zeile("sitzungen", s["id"])}>
          <td>{wer}{' <b>(diese Sitzung)</b>' if s["id"] == eigene else ''}</td>
          <td>{esc(s["art"])}</td>
          <td>{_zeit(s["erstellt"])}</td>
          <td>{_zeit(s["gesehen"])}</td>
          <td>{_zeit(s["laeuft_ab"])}</td>
          <td><small>{esc((s["browser"] or "")[:60])}</small></td>
          <td>{"" if s["id"] == eigene else f'''
            <form method="post" action="/admin/sitzungen/widerrufen" class="vw-inline-form">
              <input type="hidden" name="id" value="{esc(s["id"])}">
              <button class="danger" type="submit">Beenden</button>
            </form>'''}</td>
        </tr>""")
    return f"""
    {kopf("Offene Sitzungen",
          "Jede Anmeldung ist hier sichtbar und einzeln beendbar. Früher war das Admin-Cookie ein fester Wert, der nie ablief.",
          aktiv="sitzungen")}
    {meldungen(query)}
    <section class="box">
      <p>Eine Sitzung läuft nach {sich.SITZUNG_STUNDEN} Stunden von selbst ab.</p>
      <form method="post" action="/admin/sitzungen/alle" class="vw-inline-form"
            data-vw-confirm="Alle anderen Sitzungen beenden?">
        <button class="danger" type="submit">Alle anderen beenden</button>
      </form>
      <div class="vw-tabelle-rollt"><table>
        <tr><th>Wer</th><th>Art</th><th>Angemeldet</th><th>Zuletzt gesehen</th><th>Läuft ab</th><th>Gerät</th><th></th></tr>
        {"".join(zeilen) or '<tr><td colspan="7" class="muted">Keine offene Sitzung.</td></tr>'}
      </table></div>
    </section>{sb.leiste(handler, "sitzungen")}"""


# ================================================================ Unternehmen

def seite_unternehmen(handler, query):
    alle = mand.liste(nur_aktive=False)
    bereit, offen, freigabe = mand.bereit_fuer_zweites()
    standorte = {u["id"]: mand.standorte_von(u["id"]) for u in alle}

    zeilen = "".join(f"""
      <tr>
        <td><b>{esc(u["name"])}</b></td>
        <td>{esc(u["kurz"])}</td>
        <td>{esc(", ".join(standorte.get(u["id"], [])) or "–")}</td>
        <td>{_zeit(u["erstellt"])}</td>
      </tr>""" for u in alle)

    if bereit:
        anlegen = """
        <form method="post" action="/admin/unternehmen/neu">
          <div class="vw-raster">
            <label>Name<input name="name" required></label>
            <label>Kurzname<input name="kurz" placeholder="z. B. feinekost"></label>
            <label>Eigenes Passwort zur Bestätigung<input type="password" name="bestaetigung" required autocomplete="current-password"></label>
          </div>
          <button class="primary" type="submit">Unternehmen anlegen</button>
        </form>"""
    else:
        punkte = []
        if offen:
            punkte.append(
                f"In den älteren Programmteilen filtern noch <b>{offen}</b> "
                "Abfragen nicht nach Unternehmen. Würde jetzt ein zweites "
                "Unternehmen angelegt, könnten dessen Daten dort auftauchen. "
                "Diese Arbeit läuft in AP03 bis AP11 und ist einzeln "
                "nachvollziehbar in <code>docs/MANDANTEN_ABFRAGEN.md</code>."
            )
        else:
            punkte.append("Alle Abfragen filtern nach Unternehmen.")
        for luecke in mand.OFFENE_LUECKEN:
            punkte.append(f"Noch offen: {esc(luecke)}.")
        if not freigabe:
            punkte.append(
                "Die <b>ausdrückliche Freigabe</b> fehlt. Sie wird nicht hier "
                "angeklickt, sondern auf dem Server gesetzt – damit sie nicht "
                "versehentlich oder über einen manipulierten Aufruf gesetzt "
                f"werden kann: <code>{mand.FREIGABE_VARIABLE}=1</code> in der "
                "Dienstkonfiguration, dann Dienst neu starten. Vorher müssen "
                "die unternehmensübergreifenden Zugriffstests bestanden sein."
            )
        else:
            punkte.append("Die Freigabe des Betreibers liegt vor.")
        anlegen = ('<div class="error"><p><b>Ein zweites Unternehmen ist nicht '
                   'freigeschaltet.</b></p><ul>'
                   + "".join(f"<li>{s}</li>" for s in punkte)
                   + '</ul><p class="vw-klein">Der Zähler allein schaltet nichts '
                     'frei. Er ist eine Hilfszahl aus einer Textsuche im '
                     'Programm, kein Sicherheitsnachweis.</p></div>')

    return f"""
    {kopf("Unternehmen",
          "Jeder Datensatz gehört genau einem Unternehmen. Zwischen Unternehmen wird nichts geteilt und nichts abgeglichen.",
          aktiv="unternehmen")}
    {meldungen(query)}
    <section class="box">
      <div class="vw-tabelle-rollt"><table>
        <tr><th>Unternehmen</th><th>Kurzname</th><th>Standorte</th><th>Angelegt</th></tr>
        {zeilen}
      </table></div>
    </section>
    <section class="box"><h2>Weiteres Unternehmen</h2>{anlegen}</section>"""


# ================================================================ Protokoll

def seite_protokoll(handler, query):
    bereich = (query.get("bereich", [""])[0] or "").strip()
    eintraege = sich.protokoll(bereich=bereich, grenze=300)
    bereiche = sorted({e["bereich"] for e in sich.protokoll(grenze=1000)})
    wahl = "".join(
        f'<option value="{esc(b)}"{" selected" if b == bereich else ""}>{esc(b)}</option>'
        for b in bereiche
    )
    zeilen = "".join(f"""
      <tr>
        <td>{_zeit(e["zeit"])}</td>
        <td>{esc(e["wer"])}</td>
        <td>{esc(e["bereich"])}</td>
        <td>{esc(e["objekt"])}</td>
        <td>{esc(e["was"])}</td>
        <td>{esc(e["vorher"][:90])}</td>
        <td>{esc(e["nachher"][:90])}</td>
      </tr>""" for e in eintraege)
    return f"""
    {kopf("Änderungsprotokoll",
          "Wer hat was wann geändert – mit dem Wert davor und danach.",
          aktiv="protokoll")}
    <section class="box">
      <form method="get" action="/admin/protokoll" class="vw-inline-form">
        <label>Bereich<select name="bereich"><option value="">alle</option>{wahl}</select></label>
        <button type="submit">Anzeigen</button>
      </form>
      <div class="vw-tabelle-rollt"><table>
        <tr><th>Zeitpunkt</th><th>Wer</th><th>Bereich</th><th>Objekt</th><th>Was</th><th>Vorher</th><th>Nachher</th></tr>
        {zeilen or '<tr><td colspan="7" class="muted">Noch keine Einträge.</td></tr>'}
      </table></div>
    </section>"""
