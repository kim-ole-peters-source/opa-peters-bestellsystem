#!/usr/bin/env python3
"""Externe Kundenbestellungen aus dem Webshop opapeters.de.

Dieses Modul haelt die Bestellungen der Kundschaft voellig getrennt von den
internen Standortbestellungen. Es legt eigene Tabellen an und fasst die
bestehende Logik nicht an.

Aufbau:
  kb_bestellungen   - eine Zeile je Kundenbestellung
  kb_posten         - die bestellten Artikel
  kb_dokumente      - Bestaetigung, Produktionsauftrag und weitere Dateien
"""

import os
import json
import hmac
import hashlib
import sqlite3
from datetime import datetime, date, timedelta

DB_PATH = None

# Eine Bestellung ist entweder offen oder erledigt. Mehr braucht es nicht.
STATUS_FOLGE = [
    ("offen", "Offen"),
    ("erledigt", "Erledigt"),
]
STATUS_NAMEN = dict(STATUS_FOLGE)
OFFENE_STATUS = ("offen",)

# Fruehere Zwischenstaende auf die beiden Zustaende abbilden.
ALTE_STATUS = {
    "neu": "offen",
    "gesehen": "offen",
    "produktion": "offen",
    "bereit": "offen",
    "abgeholt": "erledigt",
    "storniert": "erledigt",
}


def init(db_pfad):
    """Legt die Tabellen an. Mehrfaches Aufrufen ist unschaedlich."""
    global DB_PATH
    DB_PATH = db_pfad
    con = _db()
    cur = con.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_bestellungen (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            quelle TEXT NOT NULL DEFAULT 'webshop',
            fremd_id TEXT NOT NULL,
            bestellnummer TEXT NOT NULL,
            bestellt_am TEXT,
            eingegangen_am TEXT NOT NULL,
            kunde_name TEXT,
            kunde_email TEXT,
            kunde_telefon TEXT,
            kunde_adresse TEXT,
            abholdatum TEXT,
            abholzeit TEXT,
            summe REAL NOT NULL DEFAULT 0,
            waehrung TEXT NOT NULL DEFAULT 'EUR',
            zahlart TEXT,
            zahlstatus TEXT,
            status TEXT NOT NULL DEFAULT 'offen',
            kundennotiz TEXT,
            interne_notiz TEXT,
            rohdaten TEXT,
            geaendert_am TEXT,
            UNIQUE(quelle, fremd_id)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_posten (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bestellung_id INTEGER NOT NULL,
            produkt TEXT NOT NULL,
            variante TEXT,
            menge REAL NOT NULL DEFAULT 1,
            einzelpreis REAL NOT NULL DEFAULT 0,
            gesamtpreis REAL NOT NULL DEFAULT 0,
            hinweis TEXT,
            FOREIGN KEY(bestellung_id) REFERENCES kb_bestellungen(id)
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS kb_dokumente (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bestellung_id INTEGER NOT NULL,
            art TEXT NOT NULL,
            titel TEXT NOT NULL,
            dateiname TEXT NOT NULL,
            erstellt_am TEXT NOT NULL,
            FOREIGN KEY(bestellung_id) REFERENCES kb_bestellungen(id)
        )
        """
    )
    cur.execute("CREATE INDEX IF NOT EXISTS kb_abholdatum ON kb_bestellungen(abholdatum)")
    cur.execute("CREATE INDEX IF NOT EXISTS kb_status ON kb_bestellungen(status)")

    # Frueher gab es mehr Zwischenstaende. Vorhandene Eintraege nachziehen.
    for alt, neu in ALTE_STATUS.items():
        cur.execute("UPDATE kb_bestellungen SET status=? WHERE status=?", (neu, alt))

    con.commit()
    con.close()


def _db():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    return con


def geheimnis():
    """Gemeinsamer Schluessel mit der Webseite."""
    return os.environ.get("WEBSHOP_SECRET", "")


def signatur_pruefen(rohdaten, mitgeschickt):
    """Vergleicht die Signatur zeitkonstant. Ohne Schluessel wird abgelehnt."""
    schluessel = geheimnis()
    if not schluessel or not mitgeschickt:
        return False
    erwartet = hmac.new(schluessel.encode("utf-8"), rohdaten, hashlib.sha256).hexdigest()
    return hmac.compare_digest(erwartet, str(mitgeschickt).strip())


def _zahl(wert, standard=0.0):
    try:
        return float(str(wert).replace(",", ".").strip())
    except Exception:
        return standard


def _text(wert):
    if wert is None:
        return ""
    return str(wert).strip()


def _iso_datum(wert):
    """Nimmt gaengige Schreibweisen an und gibt JJJJ-MM-TT zurueck."""
    roh = _text(wert)
    if not roh:
        return ""
    roh = roh.replace("/", "-").replace(".", "-")
    teile = roh.split("T")[0].split(" ")[0].split("-")
    try:
        if len(teile) == 3 and len(teile[0]) == 4:
            return date(int(teile[0]), int(teile[1]), int(teile[2])).isoformat()
        if len(teile) == 3:
            return date(int(teile[2]), int(teile[1]), int(teile[0])).isoformat()
    except Exception:
        return ""
    return ""


def aufnehmen(daten):
    """Speichert eine Bestellung. Eine bereits bekannte wird aktualisiert.

    Rueckgabe: (erfolg, meldung, id)
    """
    fremd_id = _text(daten.get("fremd_id") or daten.get("bestellnummer"))
    if not fremd_id:
        return False, "Es fehlt die Bestellnummer.", None

    posten = daten.get("posten") or []
    if not isinstance(posten, list):
        return False, "Die Positionen haben ein unerwartetes Format.", None

    quelle = _text(daten.get("quelle")) or "webshop"
    jetzt = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    werte = {
        "quelle": quelle,
        "fremd_id": fremd_id,
        "bestellnummer": _text(daten.get("bestellnummer")) or fremd_id,
        "bestellt_am": _text(daten.get("bestellt_am")),
        "kunde_name": _text(daten.get("kunde_name")),
        "kunde_email": _text(daten.get("kunde_email")),
        "kunde_telefon": _text(daten.get("kunde_telefon")),
        "kunde_adresse": _text(daten.get("kunde_adresse")),
        "abholdatum": _iso_datum(daten.get("abholdatum")),
        "abholzeit": _text(daten.get("abholzeit")),
        "summe": _zahl(daten.get("summe")),
        "waehrung": _text(daten.get("waehrung")) or "EUR",
        "zahlart": _text(daten.get("zahlart")),
        "zahlstatus": _text(daten.get("zahlstatus")),
        "kundennotiz": _text(daten.get("kundennotiz")),
        "rohdaten": json.dumps(daten, ensure_ascii=False),
        "geaendert_am": jetzt,
    }

    con = _db()
    cur = con.cursor()
    vorhanden = cur.execute(
        "SELECT id FROM kb_bestellungen WHERE quelle=? AND fremd_id=?", (quelle, fremd_id)
    ).fetchone()

    if vorhanden:
        bestell_id = vorhanden["id"]
        spalten = ", ".join(f"{name}=?" for name in werte if name not in ("quelle", "fremd_id"))
        argumente = [werte[name] for name in werte if name not in ("quelle", "fremd_id")]
        cur.execute(f"UPDATE kb_bestellungen SET {spalten} WHERE id=?", argumente + [bestell_id])
        cur.execute("DELETE FROM kb_posten WHERE bestellung_id=?", (bestell_id,))
        meldung = "Bestellung aktualisiert."
    else:
        werte["eingegangen_am"] = jetzt
        roh_status = _text(daten.get("status"))
        werte["status"] = ALTE_STATUS.get(roh_status, roh_status) if roh_status in ALTE_STATUS or roh_status in STATUS_NAMEN else "offen"
        namen = ", ".join(werte.keys())
        platzhalter = ", ".join("?" for _ in werte)
        cur.execute(
            f"INSERT INTO kb_bestellungen ({namen}) VALUES ({platzhalter})", list(werte.values())
        )
        bestell_id = cur.lastrowid
        meldung = "Bestellung aufgenommen."

    for eintrag in posten:
        if not isinstance(eintrag, dict):
            continue
        cur.execute(
            """
            INSERT INTO kb_posten
                (bestellung_id, produkt, variante, menge, einzelpreis, gesamtpreis, hinweis)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bestell_id,
                _text(eintrag.get("produkt")) or "Ohne Bezeichnung",
                _text(eintrag.get("variante")),
                _zahl(eintrag.get("menge"), 1),
                _zahl(eintrag.get("einzelpreis")),
                _zahl(eintrag.get("gesamtpreis")),
                _text(eintrag.get("hinweis")),
            ),
        )

    con.commit()
    con.close()
    return True, meldung, bestell_id


def liste(status=None, von=None, bis=None, suche=None, grenze=300):
    """Bestellungen, neueste zuerst."""
    bedingungen = []
    argumente = []
    if status == "offen":
        bedingungen.append("status IN (%s)" % ", ".join("?" for _ in OFFENE_STATUS))
        argumente.extend(OFFENE_STATUS)
    elif status and status != "alle":
        bedingungen.append("status=?")
        argumente.append(status)
    if von:
        bedingungen.append("abholdatum >= ?")
        argumente.append(von)
    if bis:
        bedingungen.append("abholdatum <= ?")
        argumente.append(bis)
    if suche:
        bedingungen.append("(kunde_name LIKE ? OR bestellnummer LIKE ? OR kunde_email LIKE ?)")
        muster = f"%{suche}%"
        argumente.extend([muster, muster, muster])

    wo = (" WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
    con = _db()
    zeilen = con.execute(
        f"SELECT * FROM kb_bestellungen{wo} ORDER BY eingegangen_am DESC, id DESC LIMIT ?",
        argumente + [grenze],
    ).fetchall()
    ergebnis = [dict(z) for z in zeilen]
    for eintrag in ergebnis:
        eintrag["posten"] = [
            dict(p)
            for p in con.execute(
                "SELECT * FROM kb_posten WHERE bestellung_id=? ORDER BY id", (eintrag["id"],)
            ).fetchall()
        ]
    con.close()
    return ergebnis


def details(bestell_id):
    con = _db()
    zeile = con.execute("SELECT * FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()
    if not zeile:
        con.close()
        return None
    eintrag = dict(zeile)
    eintrag["posten"] = [
        dict(p)
        for p in con.execute(
            "SELECT * FROM kb_posten WHERE bestellung_id=? ORDER BY id", (bestell_id,)
        ).fetchall()
    ]
    eintrag["dokumente"] = [
        dict(d)
        for d in con.execute(
            "SELECT * FROM kb_dokumente WHERE bestellung_id=? ORDER BY id", (bestell_id,)
        ).fetchall()
    ]
    con.close()
    return eintrag


def status_setzen(bestell_id, neuer_status):
    if neuer_status not in STATUS_NAMEN:
        return False
    con = _db()
    con.execute(
        "UPDATE kb_bestellungen SET status=?, geaendert_am=? WHERE id=?",
        (neuer_status, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bestell_id),
    )
    con.commit()
    con.close()
    return True


def notiz_setzen(bestell_id, notiz):
    con = _db()
    con.execute(
        "UPDATE kb_bestellungen SET interne_notiz=?, geaendert_am=? WHERE id=?",
        (notiz, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), bestell_id),
    )
    con.commit()
    con.close()
    return True


def dokument_merken(bestell_id, art, titel, dateiname):
    """Haelt fest, welche Datei zu welcher Bestellung gehoert."""
    con = _db()
    con.execute("DELETE FROM kb_dokumente WHERE bestellung_id=? AND art=?", (bestell_id, art))
    con.execute(
        "INSERT INTO kb_dokumente (bestellung_id, art, titel, dateiname, erstellt_am) VALUES (?, ?, ?, ?, ?)",
        (bestell_id, art, titel, dateiname, datetime.now().strftime("%d.%m.%Y %H:%M")),
    )
    con.commit()
    con.close()


def kalender(jahr, monat):
    """Alle Bestellungen eines Monats, nach Abholdatum gebuendelt."""
    erster = date(jahr, monat, 1)
    letzter = date(jahr + (monat == 12), (monat % 12) + 1, 1) - timedelta(days=1)
    con = _db()
    zeilen = con.execute(
        """
        SELECT id, bestellnummer, kunde_name, abholdatum, abholzeit, status, summe
        FROM kb_bestellungen
        WHERE abholdatum >= ? AND abholdatum <= ? 
        ORDER BY abholdatum, abholzeit, id
        """,
        (erster.isoformat(), letzter.isoformat()),
    ).fetchall()
    con.close()

    nach_tag = {}
    for zeile in zeilen:
        eintrag = dict(zeile)
        nach_tag.setdefault(eintrag["abholdatum"], []).append(eintrag)
    return erster, letzter, nach_tag


def ohne_termin():
    """Bestellungen, bei denen kein Abholdatum uebermittelt wurde."""
    con = _db()
    zeilen = con.execute(
        """
        SELECT id, bestellnummer, kunde_name, status, summe, eingegangen_am
        FROM kb_bestellungen
        WHERE (abholdatum IS NULL OR abholdatum = '') AND status != 'erledigt'
        ORDER BY eingegangen_am DESC
        """
    ).fetchall()
    con.close()
    return [dict(z) for z in zeilen]


def kennzahlen():
    """Zahlen fuer die Uebersicht und den Punkt in der Navigation."""
    con = _db()
    heute = date.today().isoformat()
    werte = {
        "offen_gesamt": con.execute("SELECT COUNT(*) FROM kb_bestellungen WHERE status='offen'").fetchone()[0],
        "offen": con.execute(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE status IN (%s)"
            % ", ".join("?" for _ in OFFENE_STATUS),
            OFFENE_STATUS,
        ).fetchone()[0],
        "heute": con.execute(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE abholdatum=? AND status='offen'",
            (heute,),
        ).fetchone()[0],
        "ohne_termin": con.execute(
            "SELECT COUNT(*) FROM kb_bestellungen WHERE (abholdatum IS NULL OR abholdatum='') AND status='offen'"
        ).fetchone()[0],
    }
    con.close()
    return werte


# ---------------------------------------------------------------------------
# Darstellung
#
# Die Helfer der Hauptanwendung werden bei init_ansicht uebergeben, damit dieses
# Modul nichts aus app.py importieren muss.
# ---------------------------------------------------------------------------

HELFER = {}


def init_ansicht(**helfer):
    HELFER.update(helfer)


def esc(wert):
    import html as _html

    return _html.escape(str(wert if wert is not None else ""))


def _kopf(titel, unter="", aktionen="", reiter=None, aktiv=""):
    funktion = HELFER.get("admin_kopf")
    if funktion:
        return funktion(titel, unter, aktionen, reiter, aktiv)
    return f"<header class='vw-kopf'><div class='vw-kopf-text'><h2>{esc(titel)}</h2></div></header>"


def _meldungen(msg="", error=""):
    funktion = HELFER.get("admin_meldungen")
    return funktion(msg, error) if funktion else ""


REITER = [
    ("liste", "Bestellungen", "/admin/kundenbestellungen"),
    ("kalender", "Kalender", "/admin/kundenbestellungen/kalender"),
]

MONATSNAMEN = [
    "Januar", "Februar", "März", "April", "Mai", "Juni",
    "Juli", "August", "September", "Oktober", "November", "Dezember",
]
WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def _geld(wert, waehrung="EUR"):
    zeichen = "€" if (waehrung or "EUR").upper() == "EUR" else esc(waehrung)
    return f"{wert:,.2f} {zeichen}".replace(",", "#").replace(".", ",").replace("#", ".")


def _datum_lesbar(iso):
    if not iso:
        return "–"
    try:
        return date.fromisoformat(iso).strftime("%d.%m.%Y")
    except Exception:
        return esc(iso)


def _status_marke(status):
    name = STATUS_NAMEN.get(status, status or "–")
    return f'<span class="kb-marke kb-{esc(status)}">{esc(name)}</span>'


def _posten_kurz(posten):
    if not posten:
        return "–"
    teile = []
    for eintrag in posten[:3]:
        menge = eintrag.get("menge") or 1
        menge_text = f"{int(menge)}×" if float(menge).is_integer() else f"{menge}×"
        bezeichnung = eintrag.get("produkt") or ""
        if eintrag.get("variante"):
            bezeichnung += f" ({eintrag['variante']})"
        teile.append(f"{menge_text} {bezeichnung}")
    rest = len(posten) - 3
    if rest > 0:
        teile.append(f"und {rest} weitere")
    return esc(" · ".join(teile))


def seite_liste(query_text):
    """Uebersicht aller Kundenbestellungen."""
    status = query_text("status") or "offen"
    suche = query_text("suche")
    werte = kennzahlen()

    eintraege = liste(status=status, suche=suche)

    filter_knoepfe = [("offen", "Offen"), ("erledigt", "Erledigt"), ("alle", "Alle")]
    chips = "".join(
        f'<a class="vw-chip" aria-pressed="{"true" if schluessel == status else "false"}" '
        f'href="/admin/kundenbestellungen?status={esc(schluessel)}">{esc(name)}</a>'
        for schluessel, name in filter_knoepfe
    )

    zeilen = []
    for eintrag in eintraege:
        telefon = eintrag.get("kunde_telefon")
        telefon_html = f'<small class="vw-klein-block">{esc(telefon)}</small>' if telefon else ""
        zeit = eintrag.get("abholzeit")
        zeit_html = f'<small class="vw-klein-block">{esc(zeit)}</small>' if zeit else ""
        zeilen.append(
            "<tr>"
            f'<td><a href="/admin/kundenbestellung?id={eintrag["id"]}"><b>{esc(eintrag["bestellnummer"])}</b></a>'
            f'<small class="vw-klein-block">{esc(eintrag["eingegangen_am"][:16])}</small></td>'
            f'<td>{esc(eintrag["kunde_name"]) or "–"}{telefon_html}</td>'
            f'<td>{_posten_kurz(eintrag["posten"])}</td>'
            f'<td><b>{_datum_lesbar(eintrag["abholdatum"])}</b>{zeit_html}</td>'
            f'<td>{_geld(eintrag["summe"], eintrag["waehrung"])}</td>'
            f'<td>{_status_marke(eintrag["status"])}</td>'
            "</tr>"
        )

    tabelle = (
        '<div class="vw-tabelle-wrap"><table class="vw-tabelle">'
        '<tr><th>Bestellung</th><th>Kundschaft</th><th>Inhalt</th><th>Abholung</th><th>Summe</th><th>Stand</th></tr>'
        + ("".join(zeilen) or '<tr><td colspan="6">Hier ist noch keine Bestellung eingegangen.</td></tr>')
        + "</table></div>"
    )

    kopf = _kopf(
        "Kundenbestellungen",
        f'{werte["offen"]} offen · {werte["heute"]} heute abzuholen',
        "",
        REITER,
        "liste",
    )

    hinweis_termin = ""
    if werte["ohne_termin"]:
        hinweis_termin = (
            f'<p class="vw-meldung fehler" role="alert">{werte["ohne_termin"]} Bestellung(en) ohne Abholdatum. '
            f'Sie erscheinen nicht im Kalender.</p>'
        )

    suchfeld = (
        '<form method="get" action="/admin/kundenbestellungen" class="kb-suche">'
        f'<input type="hidden" name="status" value="{esc(status)}">'
        f'<input type="search" name="suche" placeholder="Name, Bestellnummer oder E-Mail" value="{esc(suche)}">'
        '<button class="button" type="submit">Suchen</button></form>'
    )

    return f"{_meldungen(query_text('msg'), query_text('error'))}{kopf}{hinweis_termin}" \
           f'<div class="kb-filter">{chips}</div>{suchfeld}{tabelle}'


def seite_detail(bestell_id, query_text):
    """Alles zu einer Bestellung, mit Dokumenten und Statuswechsel."""
    eintrag = details(bestell_id)
    if not eintrag:
        return None

    posten_teile = []
    for p in eintrag["posten"]:
        variante = p.get("variante")
        variante_html = f'<small class="vw-klein-block">{esc(variante)}</small>' if variante else ""
        menge = int(p["menge"]) if float(p["menge"]).is_integer() else p["menge"]
        posten_teile.append(
            f'<tr><td><b>{esc(p["produkt"])}</b>{variante_html}</td>'
            f"<td>{menge}</td>"
            f'<td>{_geld(p["einzelpreis"], eintrag["waehrung"])}</td>'
            f'<td>{_geld(p["gesamtpreis"], eintrag["waehrung"])}</td></tr>'
        )
    posten_zeilen = "".join(posten_teile)

    dokumente = "".join(
        f'<li><a href="/orders/{esc(d["dateiname"])}" target="_blank" rel="noopener">{esc(d["titel"])}</a> '
        f'<small class="vw-klein">erstellt {esc(d["erstellt_am"])}</small></li>'
        for d in eintrag["dokumente"]
    )
    if not dokumente:
        dokumente = '<li class="vw-klein">Noch keine Unterlagen erzeugt.</li>'

    status_knoepfe = "".join(
        f'<button class="button{" primary" if schluessel == eintrag["status"] else ""}" '
        f'name="status" value="{esc(schluessel)}" type="submit">{esc(name)}</button> '
        for schluessel, name in STATUS_FOLGE
    )

    adresse = esc(eintrag["kunde_adresse"]).replace("\n", "<br>") if eintrag.get("kunde_adresse") else "–"

    kopf = _kopf(
        f'Bestellung {eintrag["bestellnummer"]}',
        f'Eingegangen {esc(eintrag["eingegangen_am"][:16])} · {_status_marke(eintrag["status"])}',
        '<a class="button" href="/admin/kundenbestellungen">Zurück zur Liste</a>',
    )

    return f"""{_meldungen(query_text('msg'), query_text('error'))}{kopf}
    <div class="kb-spalten">
      <section class="kb-block">
        <h3>Kundschaft</h3>
        <p><b>{esc(eintrag["kunde_name"]) or "–"}</b><br>
        {f'<a href="mailto:{esc(eintrag["kunde_email"])}">{esc(eintrag["kunde_email"])}</a><br>' if eintrag.get("kunde_email") else ""}
        {f'<a href="tel:{esc(eintrag["kunde_telefon"])}">{esc(eintrag["kunde_telefon"])}</a>' if eintrag.get("kunde_telefon") else ""}</p>
        <p class="vw-klein">{adresse}</p>
      </section>
      <section class="kb-block">
        <h3>Abholung</h3>
        <p class="kb-gross">{_datum_lesbar(eintrag["abholdatum"])}</p>
        {f'<p>{esc(eintrag["abholzeit"])}</p>' if eintrag.get("abholzeit") else ""}
        <p class="vw-klein">Zahlart: {esc(eintrag["zahlart"]) or "–"}<br>
        Zahlung: {esc(eintrag["zahlstatus"]) or "–"}</p>
      </section>
    </div>

    <section class="kb-block">
      <h3>Bestellte Artikel</h3>
      <div class="vw-tabelle-wrap"><table class="vw-tabelle">
        <tr><th>Artikel</th><th>Menge</th><th>Einzeln</th><th>Gesamt</th></tr>
        {posten_zeilen or '<tr><td colspan="4">Keine Positionen übermittelt.</td></tr>'}
        <tr><td colspan="3"><b>Summe</b></td><td><b>{_geld(eintrag["summe"], eintrag["waehrung"])}</b></td></tr>
      </table></div>
      {f'<p><b>Nachricht der Kundschaft:</b><br>{esc(eintrag["kundennotiz"])}</p>' if eintrag.get("kundennotiz") else ""}
    </section>

    <section class="kb-block">
      <h3>Unterlagen</h3>
      <ul class="kb-dokumente">{dokumente}</ul>
      <form method="post" action="/admin/kundenbestellung/produktionsauftrag">
        <input type="hidden" name="id" value="{eintrag["id"]}">
        <button class="button" type="submit">Produktionsauftrag erzeugen</button>
      </form>
    </section>

    <section class="kb-block">
      <h3>Stand ändern</h3>
      <form method="post" action="/admin/kundenbestellung/status">
        <input type="hidden" name="id" value="{eintrag["id"]}">
        {status_knoepfe}
      </form>
    </section>

    <section class="kb-block">
      <h3>Interne Notiz</h3>
      <form method="post" action="/admin/kundenbestellung/notiz">
        <input type="hidden" name="id" value="{eintrag["id"]}">
        <textarea name="notiz" rows="3" placeholder="Nur intern sichtbar">{esc(eintrag.get("interne_notiz"))}</textarea>
        <button class="button" type="submit">Notiz speichern</button>
      </form>
    </section>
    """


def seite_kalender(query_text):
    """Monatsansicht aller Abholtermine."""
    heute = date.today()
    try:
        jahr = int(query_text("jahr") or heute.year)
        monat = int(query_text("monat") or heute.month)
        if not 1 <= monat <= 12:
            raise ValueError
    except ValueError:
        jahr, monat = heute.year, heute.month

    erster, letzter, nach_tag = kalender(jahr, monat)

    vor_monat = (erster - timedelta(days=1))
    nach_monat = (letzter + timedelta(days=1))

    # Montag als Wochenanfang.
    vorlauf = erster.weekday()
    zellen = []
    for _ in range(vorlauf):
        zellen.append('<td class="kb-leer"></td>')

    tag = erster
    while tag <= letzter:
        termine = nach_tag.get(tag.isoformat(), [])
        inhalt = "".join(
            f'<a class="kb-termin kb-{esc(t["status"])}" href="/admin/kundenbestellung?id={t["id"]}" '
            f'title="{esc(t["kunde_name"])} · {_geld(t["summe"])}">'
            f'{esc(t["abholzeit"]) + " " if t.get("abholzeit") else ""}{esc(t["kunde_name"] or t["bestellnummer"])}</a>'
            for t in termine
        )
        klassen = ["kb-tag"]
        if tag == heute:
            klassen.append("kb-heute")
        if tag.weekday() >= 5:
            klassen.append("kb-wochenende")
        zellen.append(
            f'<td class="{" ".join(klassen)}"><span class="kb-tagzahl">{tag.day}</span>{inhalt}</td>'
        )
        tag += timedelta(days=1)

    while len(zellen) % 7:
        zellen.append('<td class="kb-leer"></td>')

    wochen = "".join(
        "<tr>" + "".join(zellen[i : i + 7]) + "</tr>" for i in range(0, len(zellen), 7)
    )

    kopfzeile = "".join(f"<th>{tagname}</th>" for tagname in WOCHENTAGE)

    gesamt = sum(len(t) for t in nach_tag.values())
    kopf = _kopf(
        "Abholkalender",
        f"{MONATSNAMEN[monat - 1]} {jahr} · {gesamt} Abholung(en)",
        f'<a class="button" href="/admin/kundenbestellungen/kalender?jahr={vor_monat.year}&monat={vor_monat.month}">← {MONATSNAMEN[vor_monat.month - 1]}</a> '
        f'<a class="button" href="/admin/kundenbestellungen/kalender?jahr={heute.year}&monat={heute.month}">Heute</a> '
        f'<a class="button" href="/admin/kundenbestellungen/kalender?jahr={nach_monat.year}&monat={nach_monat.month}">{MONATSNAMEN[nach_monat.month - 1]} →</a>',
        REITER,
        "kalender",
    )

    offene_ohne = ohne_termin()
    hinweis = ""
    if offene_ohne:
        punkte = "".join(
            f'<li><a href="/admin/kundenbestellung?id={o["id"]}">{esc(o["bestellnummer"])} · {esc(o["kunde_name"])}</a></li>'
            for o in offene_ohne[:10]
        )
        hinweis = (
            '<section class="kb-block"><h3>Ohne Abholdatum</h3>'
            '<p class="vw-klein">Diese Bestellungen haben kein Datum übermittelt bekommen und stehen deshalb in keinem Tag.</p>'
            f"<ul>{punkte}</ul></section>"
        )

    return f'{_meldungen(query_text("msg"), query_text("error"))}{kopf}' \
           f'<div class="vw-tabelle-wrap"><table class="kb-kalender"><tr>{kopfzeile}</tr>{wochen}</table></div>{hinweis}'


STIL = """
<style id="kb-stil">
.kb-filter{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.kb-suche{display:flex;gap:8px;margin:0 0 18px;flex-wrap:wrap}
.kb-suche input[type=search]{flex:1 1 240px;padding:9px 12px;border:1px solid #d9cbb8;border-radius:6px}
.kb-marke{display:inline-block;padding:3px 9px;border-radius:30px;font-size:12px;font-weight:700;white-space:nowrap}
.kb-marke.kb-offen{background:#58718d;color:#fff}
.kb-marke.kb-erledigt{background:#eee;color:#555}
.kb-spalten{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;margin-bottom:16px}
.kb-block{background:#faf3e9;border-radius:10px;padding:18px 20px;margin-bottom:16px}
.kb-block h3{margin:0 0 10px;font-size:16px}
.kb-gross{font-size:24px;font-weight:700;margin:0}
.kb-dokumente{margin:0;padding-left:18px}
.kb-kalender{width:100%;border-collapse:collapse;table-layout:fixed}
.kb-kalender th{padding:8px 4px;font-size:12px;text-transform:uppercase;letter-spacing:1px;color:#58718d}
.kb-kalender td{border:1px solid #e5dccd;vertical-align:top;height:96px;padding:4px;width:14.28%}
.kb-kalender td.kb-leer{background:#faf8f4}
.kb-kalender td.kb-wochenende{background:#faf8f4}
.kb-kalender td.kb-heute{outline:2px solid #58718d;outline-offset:-2px}
.kb-tagzahl{display:block;font-size:12px;font-weight:700;color:#8a8279;margin-bottom:3px}
.kb-termin{display:block;font-size:11px;line-height:1.3;padding:3px 5px;margin-bottom:3px;border-radius:4px;
  background:#edf2f5;color:#2a1f18;text-decoration:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kb-termin:hover{background:#58718d;color:#fff}
.kb-termin.kb-erledigt{background:#eee;color:#777;text-decoration:line-through}
@media(max-width:700px){
  .kb-kalender td{height:auto;min-height:56px}
  .kb-termin{font-size:10px}
}
</style>
"""
