#!/usr/bin/env python3
"""AP13: Verwaltungsseite „System“ – Programmversion, GitHub-Stand, Arbeitspaket, Betriebsart, letztes Update; in der Entwicklungsinstanz
außerdem der Aktualisierungswunsch (siehe systemstand.py). Recht: einstellungen.verwalten (zentral in zugriffsstandorte.ALTSEITEN_RECHTE)."""
import html

import systemstand as ss

H = {}
SEITE = "/admin/system"
AKTION = "/admin/system/anfordern"


def init(helfer):
    H.update(helfer)


def esc(w):
    return html.escape(str(w if w is not None else ""), quote=True)


def seite(h, query):
    i = ss.info(H["BASIS"], H["DATEN"], H["TEST_MODUS"])
    u = i["update"]
    zeilen = [("Programmversion", i["version"]), ("Arbeitspaket", i["arbeitspaket"]), ("Betriebsart", i["modus"]),
              ("GitHub-Stand (Commit)", (i["commit"] or "nicht lesbar")), ("Zweig", i["zweig"] or "nicht lesbar")]
    if i["test_modus"]:
        zeilen += [("Letztes erfolgreiches Update", (u.get("zeit", "") if u.get("status") == "ok" else "noch keines") or "noch keines"),
                   ("Letzter Lauf", (u.get("status", "–") + (" – " + u["meldung"] if u.get("meldung") else "")) if u else "–")]
    tab = "".join(f"<tr><th scope='row'>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in zeilen)
    teil = f"<section class='vw-karte'><h2>Version und Stand</h2><table class='vw-tabelle'>{tab}</table></section>"
    if i["test_modus"]:
        warte = "<p class='vw-meldung'>Eine Anforderung wartet auf Bearbeitung.</p>" if i["offen"] else ""
        token = ""
        teil += (f"<section class='vw-karte'><h2>Entwicklungsinstanz aktualisieren</h2>{warte}"
                 "<p>Hier wird nichts frei ausgeführt. Die Seite nimmt nur eine geprüfte Commit-Kennung entgegen. Ein fest installiertes Server-Skript "
                 "sichert zuerst die Testdaten, holt den Stand, prüft das Programm, startet neu, führt einen Funktionstest aus und kehrt bei einem Fehler "
                 "automatisch zum alten Stand zurück.</p>"
                 f"<form method='post' action='{AKTION}'>{token}<input type='hidden' name='aktion' value='aktualisieren'>"
                 "<label>Commit-Kennung (40 Zeichen)<input name='sha' maxlength='40' minlength='40' pattern='[0-9a-fA-F]{40}' required autocomplete='off'></label>"
                 "<button class='button' type='submit'>Diesen Stand einspielen</button></form>"
                 f"<form method='post' action='{AKTION}'>{token}<input type='hidden' name='aktion' value='zurueck'>"
                 "<button class='button secondary' type='submit'>Auf den vorherigen Stand zurück</button></form></section>")
    else:
        teil += ("<section class='vw-karte'><h2>Aktualisierung</h2><p>Die produktive Anwendung wird ausschließlich vom Betreiber über das Server-Skript "
                 "<code>update.sh</code> aktualisiert (mit Sicherung, Prüfung und Rückweg). Diese Seite ändert nichts.</p></section>")
    teil += _serverzustand()
    return H["admin_kopf"]("System", "Version und Aktualisierung", "") + H["admin_meldungen"](_p(query, "msg"), _p(query, "error")) + teil


def _serverzustand():
    """Arbeitsspeicher, Auslagerungsspeicher, Platte, Last und Hintergrundarbeiten (gemessen vom Serverwächter)."""
    import ressourcen as ress
    g = ress.gesundheit(faeden=["bestellabgleich", "sicherung", "systemwaechter"])
    m = g["messung"] or {}
    def mb(x):
        return f"{x:,} MB".replace(",", ".") if isinstance(x, int) else "–"
    swap = (f"{mb(m.get('swap_gesamt_mb', 0) - m.get('swap_frei_mb', 0))} von {mb(m.get('swap_gesamt_mb'))} belegt"
            if m.get("swap_gesamt_mb") else "keiner eingerichtet")
    zeilen = [("Arbeitsspeicher frei", f"{mb(m.get('frei_mb'))} von {mb(m.get('gesamt_mb'))}"), ("Auslagerungsspeicher (Swap)", swap),
              ("Plattenplatz frei", f"{m.get('frei_gb', '–')} GB von {m.get('gesamt_gb', '–')} GB ({m.get('frei_prozent', '–')} %)"),
              ("Speicher des Programms", mb(m.get("programm_mb"))), ("Last (5 Minuten) / Prozessorkerne", f"{m.get('last_5', '–')} / {m.get('kerne', '–')}"),
              ("Programm läuft seit", f"{g['laeuft_seit_min']} Minuten"), ("Schwere Arbeit gerade", g["schwere_arbeit"] or "keine"),
              ("Hintergrundarbeiten", "alle laufen" if not g["hintergrund_fehlt"] else "FEHLT: " + ", ".join(g["hintergrund_fehlt"])),
              ("Gemessen", m.get("zeit", "–"))]
    tab = "".join(f"<tr><th scope='row'>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in zeilen)
    warn = "".join(f"<p class='vw-meldung fehler'>{esc(t)}</p>" for t in g["warnungen"].values())
    return (f"<section class='vw-karte'><h2>Serverzustand</h2>{warn}<table class='vw-tabelle'>{tab}</table>"
            "<p class='vw-hinweis'>Die Werte werden jede Minute gemessen und ohne Kundendaten in <code>systemzustand.log</code> im Datenordner festgehalten.</p></section>")


def _p(query, name):
    return (query.get(name, [""])[0] or "").strip()


def aktion(h, form, wer):
    """-> (Ziel, Meldung, Fehler). Rechte und CSRF prüft der Verteiler vorher."""
    ok, text = ss.anfordern(H["DATEN"], H["TEST_MODUS"], str(h.form_value(form, "aktion")), str(h.form_value(form, "sha")), wer)
    if ok and H.get("protokoll"):
        H["protokoll"](wer, "system", "update", "Aktualisierung der Entwicklungsinstanz angefordert: " + str(h.form_value(form, "sha") or "zurück")[:40])
    return SEITE, (text if ok else ""), ("" if ok else text)
