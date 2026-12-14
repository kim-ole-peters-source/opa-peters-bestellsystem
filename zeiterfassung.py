#!/usr/bin/env python3
"""AP11 – Zeiterfassung am Standortgerät (PIN), Pausen, Auffälligkeiten, Freigaben, Änderungshistorie.

Es gibt keine zweite Zeiterfassung: Arbeitszeiten bleiben in ``time_entries`` (bisherige Schichten bleiben erhalten); neu sind Pausen,
Freigabe, Änderungsverlauf und die Rohbuchungen. Alle Zeiten werden in Europe/Berlin erfasst und über UTC gerechnet (Zeitumstellung,
Arbeit über Mitternacht). Nichts wird erfunden: eine laufende Schicht bekommt nie von selbst ein Ende, Pausen werden nie pauschal abgezogen,
Arbeitszeiten werden nie automatisch gekürzt.
"""
import json
from datetime import date, datetime, timedelta, timezone

import personal as per
from datenbank import verbinden, transaktion, spalte_ergaenzen
from personal import Fehler, TZ, U, con_, jetzt_text, tag

SCHICHT_MAX_LAUFEND_MIN = 16 * 60         # eine ältere laufende Schicht blockiert eine neue nicht mehr (bleibt aber als „Ende fehlt“ offen)
LANG_MIN = 10 * 60                        # Auffälligkeit: mehr als 10 Stunden brutto
KURZ_MIN = 5
H = {}


def init(helfer):
    H.update(helfer)
    struktur()
    altbestand_uebernehmen()


# ---------------------------------------------------------------- Zeit-Hilfen

def jetzt_utc():
    return datetime.now(timezone.utc).replace(second=0, microsecond=0, tzinfo=None)


def utc_text(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def utc_aus_text(text):
    return datetime.strptime(text[:16], "%Y-%m-%dT%H:%M")


def lokal_von_utc(dt):
    return dt.replace(tzinfo=timezone.utc).astimezone(TZ)


def lokal_text(dt):
    return lokal_von_utc(dt).strftime("%Y-%m-%d %H:%M")


def utc_von_lokal(text):
    """Lokale Berliner Zeit 'JJJJ-MM-TT HH:MM' → (UTC, Hinweis). Gibt es die Uhrzeit wegen der Zeitumstellung nicht, ist das ein Fehler;
    ist sie doppelt vorhanden, gilt das erste Auftreten und es gibt einen Hinweis zur Prüfung."""
    t = str(text or "").strip().replace("T", " ")
    try:
        naiv = datetime.strptime(t[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        raise Fehler("Bitte Datum und Uhrzeit angeben (JJJJ-MM-TT HH:MM).")
    erste = naiv.replace(tzinfo=TZ, fold=0)
    zweite = naiv.replace(tzinfo=TZ, fold=1)
    hin = erste.astimezone(timezone.utc).replace(tzinfo=None)
    zurueck = hin.replace(tzinfo=timezone.utc).astimezone(TZ).replace(tzinfo=None)
    if zurueck != naiv:
        raise Fehler(f"{t[:16]} gibt es wegen der Zeitumstellung nicht. Bitte eine andere Uhrzeit wählen.")
    hinweis = ""
    if erste.utcoffset() != zweite.utcoffset():
        hinweis = "Diese Uhrzeit kommt bei der Zeitumstellung zweimal vor; angenommen wurde das erste Mal – bitte prüfen."
    return hin, hinweis


def minuten(a, b):
    return int((b - a).total_seconds() // 60)


# ---------------------------------------------------------------- Struktur

def struktur():
    con = con_()
    try:
        with transaktion(con):
            for sp, d in (("unternehmen_id", "INTEGER NOT NULL DEFAULT 1"), ("beginn_utc", "TEXT"), ("ende_utc", "TEXT"), ("pause_min", "INTEGER NOT NULL DEFAULT 0"),
                          ("netto_min", "INTEGER"), ("freigabe", "TEXT NOT NULL DEFAULT 'offen'"), ("freigabe_von", "TEXT NOT NULL DEFAULT ''"), ("freigabe_am", "TEXT NOT NULL DEFAULT ''"),
                          ("schicht_status", "TEXT NOT NULL DEFAULT 'abgeschlossen'"), ("quelle", "TEXT NOT NULL DEFAULT 'alt'"), ("version", "INTEGER NOT NULL DEFAULT 1"),
                          ("storno_grund", "TEXT NOT NULL DEFAULT ''"), ("hinweis", "TEXT NOT NULL DEFAULT ''")):
                spalte_ergaenzen(con, "time_entries", sp, d)
            con.executescript("""
            CREATE TABLE IF NOT EXISTS zeit_pausen (
                id INTEGER PRIMARY KEY AUTOINCREMENT, entry_id INTEGER NOT NULL, beginn_utc TEXT NOT NULL, ende_utc TEXT, aktiv INTEGER NOT NULL DEFAULT 1
            );
            CREATE INDEX IF NOT EXISTS zeit_pausen_e ON zeit_pausen(entry_id);
            CREATE TABLE IF NOT EXISTS zeit_ereignisse (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, entry_id INTEGER, mitarbeiter_id TEXT NOT NULL, standort TEXT NOT NULL DEFAULT '',
                art TEXT NOT NULL, zeit_utc TEXT NOT NULL, bemerkung TEXT NOT NULL DEFAULT '', token TEXT, quelle TEXT NOT NULL DEFAULT 'standort', erfasst_am TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS zeit_ereignisse_token ON zeit_ereignisse(unternehmen_id, token) WHERE token IS NOT NULL AND token != '';
            CREATE TRIGGER IF NOT EXISTS zeit_ereignisse_kein_update BEFORE UPDATE ON zeit_ereignisse BEGIN SELECT RAISE(ABORT, 'Rohbuchungen sind nicht änderbar'); END;
            CREATE TRIGGER IF NOT EXISTS zeit_ereignisse_kein_delete BEFORE DELETE ON zeit_ereignisse BEGIN SELECT RAISE(ABORT, 'Rohbuchungen sind nicht löschbar'); END;
            CREATE TABLE IF NOT EXISTS zeit_aenderungen (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, entry_id INTEGER NOT NULL, art TEXT NOT NULL, zeit TEXT NOT NULL, benutzer TEXT NOT NULL DEFAULT '',
                vorher TEXT NOT NULL DEFAULT '', nachher TEXT NOT NULL DEFAULT '', netto_vorher INTEGER, netto_nachher INTEGER, grund TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS zeit_aenderungen_e ON zeit_aenderungen(entry_id);
            CREATE TRIGGER IF NOT EXISTS zeit_aenderungen_kein_update BEFORE UPDATE ON zeit_aenderungen BEGIN SELECT RAISE(ABORT, 'Änderungsverlauf ist nicht änderbar'); END;
            CREATE TRIGGER IF NOT EXISTS zeit_aenderungen_kein_delete BEFORE DELETE ON zeit_aenderungen BEGIN SELECT RAISE(ABORT, 'Änderungsverlauf ist nicht löschbar'); END;
            """)
            con.execute("CREATE INDEX IF NOT EXISTS idx_time_entries_u ON time_entries(unternehmen_id, work_date)")
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='time_export_logs'").fetchone():
                spalte_ergaenzen(con, "time_export_logs", "unternehmen_id", "INTEGER NOT NULL DEFAULT 1")      # AP11: Mandant der alten Export-Protokolle
    finally:
        con.close()


def _lokal_tolerant(text):
    """Wie utc_von_lokal, wirft aber nie: für Altbestand, der nicht verändert werden darf. -> UTC (naiv) oder None."""
    try:
        return utc_von_lokal(text)[0]
    except Fehler:
        try:
            naiv = datetime.strptime(str(text).strip()[:16], "%Y-%m-%d %H:%M")
        except ValueError:
            return None
        return naiv.replace(tzinfo=TZ, fold=0).astimezone(timezone.utc).replace(tzinfo=None)


def _nachziehen():
    """Alte Schichten, die erst nach dem Start entstanden sind (z. B. nach einem Zurückrollen und erneutem Einspielen), bekommen ebenfalls ihre UTC-Zeiten."""
    con = con_()
    try:
        offen = con.execute("SELECT 1 FROM time_entries WHERE beginn_utc IS NULL LIMIT 1").fetchone()
    finally:
        con.close()
    if offen:
        altbestand_uebernehmen()


def altbestand_uebernehmen():
    """Beim Start (mehrfach ausführbar): bisherige Schichten bekommen UTC-Zeiten und gelten als bestätigt (sie waren bisher ohne Freigabe in der Auswertung).
    Es wird nichts gelöscht oder verändert, was Dauer, Datum oder Person betrifft."""
    con = con_()
    try:
        with transaktion(con):
            for z in con.execute("SELECT id, work_date, start_time, end_time, duration_minutes FROM time_entries WHERE beginn_utc IS NULL").fetchall():
                b = _lokal_tolerant(f"{z['work_date']} {z['start_time']}")
                e = _lokal_tolerant(f"{z['work_date']} {z['end_time']}") if z["end_time"] else None
                if b is None:
                    continue
                if e is not None and e <= b:
                    e += timedelta(days=1)
                con.execute("UPDATE time_entries SET beginn_utc=?, ende_utc=?, pause_min=0, netto_min=?, freigabe='bestaetigt', freigabe_von='Übernahme Altbestand', freigabe_am=?, "
                            "schicht_status='abgeschlossen', quelle='alt' WHERE id=?", (utc_text(b), utc_text(e) if e else None, z["duration_minutes"], jetzt_text(), z["id"]))
    finally:
        con.close()


# ---------------------------------------------------------------- Berechnung

def _pausen(con, eid):
    return con.execute("SELECT * FROM zeit_pausen WHERE entry_id=? AND aktiv=1 ORDER BY beginn_utc, id", (eid,)).fetchall()


def _neu_berechnen(con, eid):
    """Abgeleitete Felder aus Beginn, Ende und Pausen. Nettoarbeitszeit = (Ende − Beginn) − Pausen, minutengenau."""
    z = con.execute("SELECT * FROM time_entries WHERE id=?", (eid,)).fetchone()
    b = utc_aus_text(z["beginn_utc"])
    e = utc_aus_text(z["ende_utc"]) if z["ende_utc"] else None
    pause = 0
    for p in _pausen(con, eid):
        if p["ende_utc"]:
            pause += minuten(utc_aus_text(p["beginn_utc"]), utc_aus_text(p["ende_utc"]))
    netto = (minuten(b, e) - pause) if e else 0
    lb = lokal_von_utc(b)
    con.execute("UPDATE time_entries SET work_date=?, start_time=?, end_time=?, duration_minutes=?, pause_min=?, netto_min=?, schicht_status=? WHERE id=?",
                (lb.strftime("%Y-%m-%d"), lb.strftime("%H:%M"), lokal_von_utc(e).strftime("%H:%M") if e else "", max(netto, 0), pause, max(netto, 0) if e else None,
                 "abgeschlossen" if e else "laufend", eid))


def _momentaufnahme(con, eid):
    z = con.execute("SELECT * FROM time_entries WHERE id=?", (eid,)).fetchone()
    return {"beginn": lokal_text(utc_aus_text(z["beginn_utc"])), "ende": lokal_text(utc_aus_text(z["ende_utc"])) if z["ende_utc"] else "",
            "pausen": [[lokal_text(utc_aus_text(p["beginn_utc"])), lokal_text(utc_aus_text(p["ende_utc"])) if p["ende_utc"] else ""] for p in _pausen(con, eid)],
            "bemerkung": z["note"] or "", "freigabe": z["freigabe"], "netto_min": z["netto_min"]}


def _verlauf(con, eid, art, benutzer, vorher, nachher, grund=""):
    con.execute("INSERT INTO zeit_aenderungen (unternehmen_id, entry_id, art, zeit, benutzer, vorher, nachher, netto_vorher, netto_nachher, grund) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (U(), eid, art, jetzt_text(), str(benutzer), json.dumps(vorher, ensure_ascii=False), json.dumps(nachher, ensure_ascii=False), vorher.get("netto_min"), nachher.get("netto_min"), str(grund)[:500]))


# ---------------------------------------------------------------- Stempeln am Standortgerät

ARTEN = {"beginn": "Arbeitsbeginn", "ende": "Arbeitsende", "pause_beginn": "Pausenbeginn", "pause_ende": "Pausenende"}


def _offene_schicht(con, mid, jetzt=None):
    z = con.execute("SELECT * FROM time_entries WHERE mitarbeiter_id=? AND unternehmen_id=? AND schicht_status='laufend' AND freigabe!='storniert' ORDER BY beginn_utc DESC LIMIT 1", (mid, U())).fetchone()
    return z


def status(mid, jetzt=None):
    """Aktueller Buchungsstatus einer Person (für die Anzeige nach der PIN-Eingabe)."""
    jetzt = jetzt or jetzt_utc()
    con = con_()
    try:
        s = _offene_schicht(con, mid)
        if not s:
            heute_lokal = lokal_von_utc(jetzt).strftime("%Y-%m-%d")
            summe = con.execute("SELECT COALESCE(SUM(netto_min),0) FROM time_entries WHERE mitarbeiter_id=? AND unternehmen_id=? AND work_date=? AND freigabe!='storniert' AND schicht_status='abgeschlossen'",
                                (mid, U(), heute_lokal)).fetchone()[0]
            return {"zustand": "aus", "text": "Nicht eingestempelt", "heute_netto_min": summe}
        offene = con.execute("SELECT * FROM zeit_pausen WHERE entry_id=? AND aktiv=1 AND ende_utc IS NULL", (s["id"],)).fetchone()
        b = utc_aus_text(s["beginn_utc"])
        pausen = _pausen(con, s["id"])
        pause_min = sum(minuten(utc_aus_text(p["beginn_utc"]), utc_aus_text(p["ende_utc"]) if p["ende_utc"] else jetzt) for p in pausen)
        return {"zustand": "pause" if offene else "arbeit", "entry_id": s["id"], "standort": s["work_location"], "seit": lokal_text(b), "seit_text": lokal_von_utc(b).strftime("%d.%m. %H:%M"),
                "pausen": len(pausen), "pause_min": pause_min, "netto_bisher_min": max(minuten(b, jetzt) - pause_min, 0),
                "pause_seit": lokal_von_utc(utc_aus_text(offene["beginn_utc"])).strftime("%H:%M") if offene else "",
                "text": ("In Pause seit " + lokal_von_utc(utc_aus_text(offene["beginn_utc"])).strftime("%H:%M")) if offene else "Eingestempelt seit " + lokal_von_utc(b).strftime("%d.%m. %H:%M")}
    finally:
        con.close()


def stempeln(mid, standort_id, standort_name, art, bemerkung="", token="", jetzt=None, quelle="standort"):
    """Eine Buchung am Standortgerät. Widersprüchliche Buchungen werden mit einer klaren Meldung abgewiesen (nichts wird gebucht):
    doppeltes Ein-/Ausstempeln, Pause ohne Arbeitszeit, mehrere Pausen gleichzeitig, laufende Arbeit an einem anderen Standort.
    Mit ``token`` (pro Formular einmalig) ist ein doppeltes Antippen unschädlich: die gleiche Buchung wird nicht zweimal gespeichert.
    -> {"meldung": …, "doppelt": bool, "status": …}"""
    _nachziehen()
    if art not in ARTEN:
        raise Fehler("Unbekannte Buchung.")
    person = H["mitarbeiter"].nach_id(mid)
    if not person or not person.get("active", True):
        raise Fehler("Diese Person ist nicht aktiv und kann nichts buchen.")
    jetzt = (jetzt or jetzt_utc()).replace(second=0, microsecond=0)
    token = str(token or "")[:80]
    con = con_()
    try:
        with transaktion(con):
            if token:
                alt = con.execute("SELECT art FROM zeit_ereignisse WHERE unternehmen_id=? AND token=?", (U(), token)).fetchone()
                if alt:
                    meldung = f"{ARTEN[alt['art']]} ist bereits gebucht."
                    return {"meldung": meldung, "doppelt": True, "status": None}
            stamm = con.execute("SELECT austritt, eintritt FROM pers_stamm WHERE mitarbeiter_id=?", (mid,)).fetchone()
            if stamm and stamm["austritt"] and lokal_von_utc(jetzt).strftime("%Y-%m-%d") > stamm["austritt"]:
                raise Fehler("Das Austrittsdatum ist überschritten. Bitte die Verwaltung fragen.")
            s = _offene_schicht(con, mid)
            if s:
                laeuft_min = minuten(utc_aus_text(s["beginn_utc"]), jetzt)
                if laeuft_min >= SCHICHT_MAX_LAUFEND_MIN and art == "beginn":
                    s = None            # alte, nie beendete Schicht bleibt als „Ende fehlt“ offen; sie blockiert die neue nicht
            eid = None
            if art == "beginn":
                if s:
                    ort = f" an {s['work_location']}" if s["work_location"] != standort_name else ""
                    raise Fehler(f"Du bist schon eingestempelt (seit {lokal_von_utc(utc_aus_text(s['beginn_utc'])).strftime('%d.%m. %H:%M')}{ort}). Bitte zuerst das Arbeitsende buchen.")
                lb = lokal_von_utc(jetzt)
                cur = con.execute("INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, mitarbeiter_id, "
                                  "unternehmen_id, beginn_utc, freigabe, schicht_status, quelle, pause_min) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
                                  (str(standort_id), standort_name, person["name"], standort_name, lb.strftime("%Y-%m-%d"), lb.strftime("%H:%M"), "", 0, str(bemerkung)[:300],
                                   lb.strftime("%d.%m.%Y %H:%M"), mid, U(), utc_text(jetzt), "offen", "laufend", quelle))
                eid = cur.lastrowid
                _verlauf(con, eid, "erfasst", person["name"], {}, _momentaufnahme(con, eid), "Arbeitsbeginn am Standortgerät")
            else:
                if not s:
                    raise Fehler("Du bist nicht eingestempelt. Bitte zuerst den Arbeitsbeginn buchen.")
                eid = s["id"]
                offene = con.execute("SELECT * FROM zeit_pausen WHERE entry_id=? AND aktiv=1 AND ende_utc IS NULL", (eid,)).fetchone()
                if s["work_location"] != standort_name and art in ("pause_beginn", "pause_ende", "ende"):
                    raise Fehler(f"Deine Arbeitszeit läuft an {s['work_location']}. Bitte dort buchen oder die Verwaltung fragen.")
                if art == "ende":
                    if offene:
                        raise Fehler("Es läuft noch eine Pause. Bitte zuerst das Pausenende buchen.")
                    if jetzt <= utc_aus_text(s["beginn_utc"]):
                        raise Fehler("Das Arbeitsende liegt nicht nach dem Arbeitsbeginn. Bitte kurz warten oder die Verwaltung fragen.")
                    con.execute("UPDATE time_entries SET ende_utc=?, version=version+1, note=CASE WHEN ?!='' THEN TRIM(COALESCE(note,'') || ' ' || ?) ELSE note END WHERE id=?", (utc_text(jetzt), str(bemerkung)[:300], str(bemerkung)[:300], eid))
                elif art == "pause_beginn":
                    if offene:
                        raise Fehler("Du bist schon in einer Pause.")
                    con.execute("INSERT INTO zeit_pausen (entry_id, beginn_utc) VALUES (?,?)", (eid, utc_text(jetzt)))
                    con.execute("UPDATE time_entries SET version=version+1 WHERE id=?", (eid,))
                else:   # pause_ende
                    if not offene:
                        raise Fehler("Es läuft keine Pause.")
                    con.execute("UPDATE zeit_pausen SET ende_utc=? WHERE id=?", (utc_text(max(jetzt, utc_aus_text(offene["beginn_utc"]))), offene["id"]))
                    con.execute("UPDATE time_entries SET version=version+1 WHERE id=?", (eid,))
                if bemerkung and art != "ende":
                    con.execute("UPDATE time_entries SET note=TRIM(COALESCE(note,'') || ' ' || ?) WHERE id=?", (str(bemerkung)[:300], eid))
                _neu_berechnen(con, eid)
            con.execute("INSERT INTO zeit_ereignisse (unternehmen_id, entry_id, mitarbeiter_id, standort, art, zeit_utc, bemerkung, token, quelle, erfasst_am) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (U(), eid, mid, standort_name, art, utc_text(jetzt), str(bemerkung)[:300], token or None, quelle, jetzt_text()))
    finally:
        con.close()
    return {"meldung": ARTEN[art] + " um " + lokal_von_utc(jetzt).strftime("%H:%M") + " gebucht.", "doppelt": False, "status": status(mid, jetzt)}


# ---------------------------------------------------------------- Auffälligkeiten (nur Hinweise – es wird nie etwas korrigiert)

def _eintrag_intervall(z, jetzt):
    if not z["beginn_utc"]:        # Altbestand ohne UTC-Zeit (sollte _nachziehen schon erledigt haben): nie abstürzen
        b0 = _lokal_tolerant(f"{z['work_date']} {z['start_time']}") or jetzt_utc()
        e0 = _lokal_tolerant(f"{z['work_date']} {z['end_time']}") if z["end_time"] else None
        return b0, (e0 + timedelta(days=1) if e0 is not None and e0 <= b0 else e0)
    b = utc_aus_text(z["beginn_utc"])
    e = utc_aus_text(z["ende_utc"]) if z["ende_utc"] else None
    return b, e


def auffaelligkeiten(con, z, jetzt=None):
    """Liste (Schlüssel, Text) für eine Schicht. Rein beschreibend."""
    jetzt = jetzt or jetzt_utc()
    erg = []
    b, e = _eintrag_intervall(z, jetzt)
    if z["freigabe"] == "storniert":
        return erg
    pausen = _pausen(con, z["id"])
    offene_pause = any(not p["ende_utc"] for p in pausen)
    if not e:
        alter = minuten(b, jetzt)
        if lokal_von_utc(b).date() < lokal_von_utc(jetzt).date() and alter >= 12 * 60 or alter >= SCHICHT_MAX_LAUFEND_MIN:
            erg.append(("ende_fehlt", "Arbeitsende fehlt"))
        else:
            erg.append(("laeuft", "Schicht läuft noch"))
        if offene_pause and ("ende_fehlt", "Arbeitsende fehlt") in erg:
            erg.append(("pause_offen", "Pause nicht abgeschlossen"))
        elif offene_pause:
            erg.append(("pause_offen", "Pause läuft"))
    else:
        if e <= b:
            erg.append(("unplausibel", "Ende liegt nicht nach dem Beginn"))
        if offene_pause:
            erg.append(("pause_offen", "Pause nicht abgeschlossen"))
        if b > jetzt + timedelta(minutes=5) or e > jetzt + timedelta(minutes=5):
            erg.append(("unplausibel", "Zeit liegt in der Zukunft"))
        brutto = minuten(b, e)
        if brutto > LANG_MIN:
            erg.append(("lang", f"Auffällig lange Dauer ({per.stunden_text(brutto)} brutto)"))
        if 0 <= brutto < KURZ_MIN:
            erg.append(("unplausibel", "Sehr kurze Schicht"))
        netto = z["netto_min"] or 0
        pause = z["pause_min"] or 0
        if netto > 9 * 60 and pause < 45:
            erg.append(("pause_fehlt", "Mehr als 9 Std. Arbeit, Pause unter 45 Min. – bitte prüfen"))
        elif netto > 6 * 60 and pause < 30:
            erg.append(("pause_fehlt", "Mehr als 6 Std. Arbeit, Pause unter 30 Min. – bitte prüfen"))
    for p in pausen:
        pb = utc_aus_text(p["beginn_utc"])
        pe = utc_aus_text(p["ende_utc"]) if p["ende_utc"] else None
        if pb < b or (e and pb > e) or (pe and e and pe > e):
            erg.append(("unplausibel", "Pause liegt außerhalb der Arbeitszeit"))
            break
    # Überschneidung mit einer anderen Schicht derselben Person (auch an anderem Standort)
    ende_ref = e or jetzt
    for o in con.execute("SELECT * FROM time_entries WHERE mitarbeiter_id=? AND unternehmen_id=? AND id!=? AND freigabe!='storniert' AND beginn_utc IS NOT NULL", (z["mitarbeiter_id"], z["unternehmen_id"], z["id"])):
        ob = utc_aus_text(o["beginn_utc"])
        oe = utc_aus_text(o["ende_utc"]) if o["ende_utc"] else (jetzt if minuten(ob, jetzt) < SCHICHT_MAX_LAUFEND_MIN else ob)
        if ob < ende_ref and b < oe:
            erg.append(("ueberschneidung", f"Überschneidung mit einer anderen Schicht ({o['work_location']}, {lokal_von_utc(ob).strftime('%d.%m. %H:%M')})"))
            break
    if z["hinweis"]:
        erg.append(("zeitumstellung", z["hinweis"]))
    return erg


def vollstaendig_und_unauffaellig(af):
    """Nur das darf gesammelt bestätigt werden."""
    return not [a for a in af if a[0] != "laeuft"] and not any(a[0] == "laeuft" for a in af)


# ---------------------------------------------------------------- Listen

def offene_zeiten(bis_datum=None, standort=None, jetzt=None):
    """Alle nicht bestätigten, nicht stornierten Schichten – nach Datum und Standort gruppiert. Vergangene Tage bleiben, bis sie bearbeitet sind."""
    _nachziehen()
    jetzt = jetzt or jetzt_utc()
    con = con_()
    try:
        sql = "SELECT * FROM time_entries WHERE unternehmen_id=? AND freigabe='offen'"
        par = [U()]
        if bis_datum:
            sql += " AND work_date<=?"
            par.append(tag(bis_datum).isoformat())
        if standort:
            sql += " AND work_location=?"
            par.append(standort)
        gruppen = {}
        for z in con.execute(sql + " ORDER BY work_date DESC, work_location, employee_name COLLATE NOCASE, beginn_utc", par):
            af = auffaelligkeiten(con, z, jetzt)
            pausen = [(lokal_von_utc(utc_aus_text(p["beginn_utc"])).strftime("%H:%M"), lokal_von_utc(utc_aus_text(p["ende_utc"])).strftime("%H:%M") if p["ende_utc"] else "offen") for p in _pausen(con, z["id"])]
            gruppen.setdefault((z["work_date"], z["work_location"]), []).append({"z": dict(z), "auffaellig": af, "pausen": pausen, "ok": vollstaendig_und_unauffaellig(af) and bool(z["ende_utc"])})
        return gruppen
    finally:
        con.close()


def eintrag(eid):
    try:
        eid = int(eid)      # AP13: eine manipulierte Kennung in der Adresszeile ist „nicht vorhanden“, kein Serverfehler
    except (TypeError, ValueError):
        return None
    con = con_()
    try:
        z = con.execute("SELECT * FROM time_entries WHERE id=? AND unternehmen_id=?", (eid, U())).fetchone()
        if not z:
            return None
        return {"z": dict(z), "auffaellig": auffaelligkeiten(con, z), "pausen": [dict(p) for p in _pausen(con, z["id"])],
                "verlauf": [dict(r) for r in con.execute("SELECT * FROM zeit_aenderungen WHERE entry_id=? ORDER BY id", (z["id"],))],
                "roh": [dict(r) for r in con.execute("SELECT * FROM zeit_ereignisse WHERE entry_id=? ORDER BY id", (z["id"],))]}
    finally:
        con.close()


def eintraege_monat(monat, nur_bestaetigt=False, mid=""):
    _nachziehen()
    con = con_()
    try:
        sql = "SELECT * FROM time_entries WHERE unternehmen_id=? AND substr(work_date,1,7)=? AND freigabe!='storniert'"
        par = [U(), monat]
        if nur_bestaetigt:
            sql += " AND freigabe='bestaetigt'"
        if mid:
            sql += " AND mitarbeiter_id=?"
            par.append(mid)
        return [dict(r) for r in con.execute(sql + " ORDER BY work_date, beginn_utc", par)]
    finally:
        con.close()


# ---------------------------------------------------------------- Freigabe, Änderung, Storno

def _pruefe_version(z, version):
    if z is None:
        raise Fehler("Diese Arbeitszeit gibt es nicht.")
    if version is not None and int(version) != int(z["version"]):
        raise Fehler("Diese Arbeitszeit wurde inzwischen von jemand anderem geändert. Bitte die Seite neu laden und noch einmal prüfen.")


def bestaetigen(eid, version, benutzer, trotz_auffaellig=False, jetzt=None):
    """Eine Zeile bestätigen. Unvollständige (ohne Ende) nie; Auffällige nur mit ausdrücklichem Haken (wird protokolliert)."""
    con = con_()
    try:
        with transaktion(con):
            z = con.execute("SELECT * FROM time_entries WHERE id=? AND unternehmen_id=?", (int(eid), U())).fetchone()
            _pruefe_version(z, version)
            if z["freigabe"] == "bestaetigt":
                raise Fehler("Diese Arbeitszeit ist schon bestätigt.")
            if z["freigabe"] == "storniert":
                raise Fehler("Diese Arbeitszeit ist storniert.")
            if not z["ende_utc"]:
                raise Fehler("Diese Arbeitszeit hat kein Arbeitsende. Bitte zuerst bearbeiten (Ende eintragen, mit Begründung).")
            af = auffaelligkeiten(con, z, jetzt)
            if not vollstaendig_und_unauffaellig(af) and not trotz_auffaellig:
                raise Fehler("Diese Arbeitszeit ist auffällig (" + "; ".join(t for _k, t in af) + "). Bitte prüfen oder bewusst „trotzdem bestätigen“ wählen.")
            vorher = _momentaufnahme(con, z["id"])
            n = con.execute("UPDATE time_entries SET freigabe='bestaetigt', freigabe_von=?, freigabe_am=?, version=version+1 WHERE id=? AND version=?", (str(benutzer), jetzt_text(), z["id"], z["version"])).rowcount
            if not n:
                raise Fehler("Diese Arbeitszeit wurde gleichzeitig geändert. Bitte neu laden.")
            nachher = _momentaufnahme(con, z["id"])
            _verlauf(con, z["id"], "bestaetigt", benutzer, vorher, nachher, ("Trotz Auffälligkeit bestätigt: " + "; ".join(t for _k, t in af)) if af and not vollstaendig_und_unauffaellig(af) else "")
    finally:
        con.close()


def sammel_bestaetigen(paare, benutzer, jetzt=None):
    """Mehrere Zeilen auf einmal – aber nur vollständige und unauffällige. Alles andere bleibt offen und wird gemeldet.
    ``paare``: [(id, version)]. -> {"bestaetigt": n, "uebersprungen": [(id, Grund)]}"""
    ok, uebersprungen = 0, []
    for eid, version in paare:
        con = con_()
        try:
            z = con.execute("SELECT * FROM time_entries WHERE id=? AND unternehmen_id=?", (int(eid), U())).fetchone()
            if z is None:
                uebersprungen.append((eid, "gibt es nicht"))
                continue
            af = auffaelligkeiten(con, z, jetzt)
            if not z["ende_utc"] or not vollstaendig_und_unauffaellig(af):
                uebersprungen.append((eid, "unvollständig oder auffällig – bitte einzeln prüfen"))
                continue
        finally:
            con.close()
        try:
            bestaetigen(eid, version, benutzer, jetzt=jetzt)
            ok += 1
        except Fehler as exc:
            uebersprungen.append((eid, str(exc)))
    return {"bestaetigt": ok, "uebersprungen": uebersprungen}


def aendern(eid, version, beginn, ende, pausen, bemerkung, grund, benutzer, jetzt=None):
    """Zeiten bearbeiten (lokale Zeit 'JJJJ-MM-TT HH:MM'). Die Rohbuchungen bleiben unverändert; der Änderungsverlauf hält Original,
    neuen Stand, Nettoarbeitszeit vorher/nachher, Benutzer, Zeitpunkt und Begründung fest. Eine bestätigte Arbeitszeit wird dadurch wieder offen."""
    if not str(grund or "").strip():
        raise Fehler("Bitte die Änderung begründen.")
    b_utc, hinw1 = utc_von_lokal(beginn)
    e_utc, hinw2 = (utc_von_lokal(ende) if str(ende or "").strip() else (None, ""))
    if e_utc is not None and e_utc <= b_utc:
        raise Fehler("Das Ende muss nach dem Beginn liegen.")
    neu_pausen, hinw3 = [], ""
    for pb, pe in pausen or []:
        if not str(pb or "").strip():
            continue
        pbu, h = utc_von_lokal(pb)
        peu, h2 = utc_von_lokal(pe) if str(pe or "").strip() else (None, "")
        hinw3 = hinw3 or h or h2
        if peu is not None and peu <= pbu:
            raise Fehler("Eine Pause endet vor ihrem Beginn.")
        if pbu < b_utc or (e_utc and (pbu > e_utc or (peu and peu > e_utc))):
            raise Fehler("Eine Pause liegt außerhalb der Arbeitszeit.")
        neu_pausen.append((pbu, peu))
    neu_pausen.sort(key=lambda p: p[0])
    for i in range(len(neu_pausen) - 1):
        if neu_pausen[i][1] is None or neu_pausen[i][1] > neu_pausen[i + 1][0]:
            raise Fehler("Pausen überschneiden sich.")
    con = con_()
    try:
        with transaktion(con):
            z = con.execute("SELECT * FROM time_entries WHERE id=? AND unternehmen_id=?", (int(eid), U())).fetchone()
            _pruefe_version(z, version)
            if z["freigabe"] == "storniert":
                raise Fehler("Diese Arbeitszeit ist storniert.")
            vorher = _momentaufnahme(con, z["id"])
            n = con.execute("UPDATE time_entries SET beginn_utc=?, ende_utc=?, note=?, freigabe='offen', freigabe_von='', freigabe_am='', version=version+1, hinweis=?, quelle=CASE WHEN quelle='standort' THEN 'standort+bearbeitet' ELSE quelle END "
                            "WHERE id=? AND version=?", (utc_text(b_utc), utc_text(e_utc) if e_utc else None, str(bemerkung or "")[:300], hinw1 or hinw2 or hinw3, z["id"], z["version"])).rowcount
            if not n:
                raise Fehler("Diese Arbeitszeit wurde gleichzeitig geändert. Bitte neu laden.")
            con.execute("UPDATE zeit_pausen SET aktiv=0 WHERE entry_id=?", (z["id"],))      # alte Pausen bleiben (inaktiv) erhalten
            for pbu, peu in neu_pausen:
                con.execute("INSERT INTO zeit_pausen (entry_id, beginn_utc, ende_utc) VALUES (?,?,?)", (z["id"], utc_text(pbu), utc_text(peu) if peu else None))
            _neu_berechnen(con, z["id"])
            nachher = _momentaufnahme(con, z["id"])
            art = "geaendert_nach_freigabe" if z["freigabe"] == "bestaetigt" else "geaendert"
            _verlauf(con, z["id"], art, benutzer, vorher, nachher, grund + (" – erneute Freigabe erforderlich" if z["freigabe"] == "bestaetigt" else ""))
    finally:
        con.close()


def stornieren(eid, version, grund, benutzer):
    """Stornieren statt löschen: die Schicht bleibt mit allem Verlauf erhalten, zählt aber nicht mehr."""
    if not str(grund or "").strip():
        raise Fehler("Bitte begründen, warum die Arbeitszeit storniert wird.")
    con = con_()
    try:
        with transaktion(con):
            z = con.execute("SELECT * FROM time_entries WHERE id=? AND unternehmen_id=?", (int(eid), U())).fetchone()
            _pruefe_version(z, version)
            if z["freigabe"] == "storniert":
                raise Fehler("Diese Arbeitszeit ist schon storniert.")
            vorher = _momentaufnahme(con, z["id"])
            con.execute("UPDATE time_entries SET freigabe='storniert', storno_grund=?, version=version+1, schicht_status=CASE WHEN schicht_status='laufend' THEN 'abgeschlossen' ELSE schicht_status END WHERE id=?", (str(grund)[:300], z["id"]))
            nachher = _momentaufnahme(con, z["id"])
            nachher["freigabe"] = "storniert"
            _verlauf(con, z["id"], "storniert", benutzer, vorher, nachher, grund)
    finally:
        con.close()


def freigabe_zuruecknehmen(eid, version, grund, benutzer):
    if not str(grund or "").strip():
        raise Fehler("Bitte begründen, warum die Freigabe zurückgenommen wird.")
    con = con_()
    try:
        with transaktion(con):
            z = con.execute("SELECT * FROM time_entries WHERE id=? AND unternehmen_id=?", (int(eid), U())).fetchone()
            _pruefe_version(z, version)
            if z["freigabe"] != "bestaetigt":
                raise Fehler("Diese Arbeitszeit ist nicht bestätigt.")
            vorher = _momentaufnahme(con, z["id"])
            con.execute("UPDATE time_entries SET freigabe='offen', freigabe_von='', freigabe_am='', version=version+1 WHERE id=?", (z["id"],))
            _verlauf(con, z["id"], "freigabe_zurueckgenommen", benutzer, vorher, _momentaufnahme(con, z["id"]), grund)
    finally:
        con.close()


def manuell_anlegen(mid, standort_id, standort_name, beginn, ende, pausen, bemerkung, grund, benutzer):
    """Nachtrag durch die Verwaltung (z. B. vergessene Buchung). Keine Erfindung: Beginn UND Ende kommen von der Verwaltung, mit Begründung; die Schicht ist offen."""
    if not str(grund or "").strip():
        raise Fehler("Bitte begründen, warum die Arbeitszeit nachgetragen wird.")
    person = H["mitarbeiter"].nach_id(mid)
    if not person:
        raise Fehler("Diese Person gibt es in diesem Unternehmen nicht.")
    b_utc, h1 = utc_von_lokal(beginn)
    e_utc, h2 = utc_von_lokal(ende)
    if e_utc <= b_utc:
        raise Fehler("Das Ende muss nach dem Beginn liegen.")
    con = con_()
    try:
        with transaktion(con):
            lb = lokal_von_utc(b_utc)
            cur = con.execute("INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, mitarbeiter_id, "
                              "unternehmen_id, beginn_utc, ende_utc, freigabe, schicht_status, quelle, hinweis) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (str(standort_id), standort_name, person["name"], standort_name, lb.strftime("%Y-%m-%d"), lb.strftime("%H:%M"), "", 0, str(bemerkung or "")[:300],
                               jetzt_text(), mid, U(), utc_text(b_utc), utc_text(e_utc), "offen", "abgeschlossen", "verwaltung", h1 or h2))
            eid = cur.lastrowid
            for pb, pe in pausen or []:
                if str(pb or "").strip() and str(pe or "").strip():
                    pbu, _ = utc_von_lokal(pb)
                    peu, _ = utc_von_lokal(pe)
                    if peu <= pbu or pbu < b_utc or peu > e_utc:
                        raise Fehler("Eine Pause ist unplausibel.")
                    con.execute("INSERT INTO zeit_pausen (entry_id, beginn_utc, ende_utc) VALUES (?,?,?)", (eid, utc_text(pbu), utc_text(peu)))
            _neu_berechnen(con, eid)
            _verlauf(con, eid, "nachgetragen", benutzer, {}, _momentaufnahme(con, eid), grund)
        return eid
    finally:
        con.close()


def bemerkung_anfuegen(mid, standort_name, text):
    """Bemerkung am Standortgerät zur laufenden Schicht (hängt an, überschreibt nichts)."""
    text = str(text or "").strip()[:200]
    if not text:
        raise Fehler("Bitte eine Bemerkung eintragen.")
    con = con_()
    try:
        with transaktion(con):
            s = _offene_schicht(con, mid)
            if not s:
                raise Fehler("Du bist nicht eingestempelt – eine Bemerkung gehört zur laufenden Arbeitszeit.")
            con.execute("UPDATE time_entries SET note=TRIM(COALESCE(note,'') || ' ' || ?), version=version+1 WHERE id=?", (text, s["id"]))
    finally:
        con.close()
