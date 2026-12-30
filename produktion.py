#!/usr/bin/env python3
"""AP08 – Automatische Produktionsplanung (Logik, ohne Webseiten).

Grundsätze
* Es gibt KEINE zweite Auftragsverwaltung: Aufgaben hängen an den Kundenaufträgen (``kb_bestellungen``/``kb_posten``). Die Termine
  rechnet ausschließlich ``termine.py`` (dieselben Regeln wie im Shop; Regeln stehen in ``onlineshop`` – Einstellungen und
  ``shop_produktionsausnahmen``).
* Aufgaben entstehen nur für Eistorten (Herstellung + Dekoration am Abholtag), Eispralinen, Mobile Eisvitrinen und Eistonnen
  (je Herstellung). Eisschalen und sonstige Waren erzeugen nie Aufgaben. Gemischte Bestellungen werden je Posten geplant.
* Der Abgleich (``abgleichen``) ist wiederholbar: Er vergleicht den gewünschten Zustand mit den vorhandenen Aufgaben und ändert nur,
  was sich wirklich unterscheidet. Aufgerufen wird er aus der dauerhaften Warteschlange des Auftragsmoduls
  (``auftraege.AKTUALISIERER``) – ein Fehler geht nie verloren, sondern wird wiederholt und ist in der Verwaltung sichtbar.
* Änderungen am Auftrag werden übernommen, ohne dass sie hier noch einmal bestätigt werden (Entscheidung des Betreibers vom
  30.12.2026). Fertig bleibt fertig, ein von Hand gewählter Tag bleibt, solange er nicht nach der Abholung liegt. Was für die
  Herstellung wichtig ist, steht als kurzer Hinweistext an der Aufgabe (Spalte ``konflikt``, Name aus der ersten Fassung).
* Keine Tageskapazitäten, keine Rohstoff- oder Rezeptplanung. Preise gehören nicht in Produktionsdaten.
"""
import hashlib
import json
import uuid
import re
from datetime import date, datetime, timedelta

import datenbank as dbk
import kundenbestellungen as kb
import termine as term

DB_PFAD = None
H = {}
AU = None                       # Auftragsmodul (Uhrzeit, Mandant)

PLAN_ARTEN = (term.ART_TORTE, term.ART_PRALINE, term.ART_VITRINE, term.ART_TONNE)
STATUS = [("offen", "Offen"), ("in_arbeit", "In Bearbeitung"), ("fertig", "Fertig"), ("storniert", "Storniert")]
STATUS_NAMEN = dict(STATUS)
TYPEN = [("herstellung", "Herstellung"), ("dekoration", "Dekoration")]
TYP_NAMEN = dict(TYPEN)
SCHLUESSELWOERTER = (("torte", term.ART_TORTE), ("praline", term.ART_PRALINE), ("vitrine", term.ART_VITRINE), ("tonne", term.ART_TONNE))
ALT_BEREICHE = {"eistorten": term.ART_TORTE, "eisvitrinen": term.ART_VITRINE, "backen": "backen"}   # alter Bereich -> Produktart
ART_MANUELL_NAMEN = {"backen": "Backen"}
ABWESENHEITS_QUELLEN = []       # AP11: Funktionen (von, bis, unternehmen_id, filter) -> Liste von Ereignissen (Urlaub, Krank, Überstundenabbau, unbezahlt)
ABWESENHEITS_ARTEN = [("urlaub", "Urlaub"), ("krank", "Krankheit"), ("ueberstunden", "Überstundenabbau"), ("unbezahlt", "Unbezahlte Abwesenheit")]


class Fehler(Exception):
    pass


def init(db_pfad, helfer, auftragsmodul):
    global DB_PFAD, AU
    DB_PFAD, AU = db_pfad, auftragsmodul
    H.update(helfer or {})
    con = dbk.verbinden(DB_PFAD)
    try:
        with dbk.transaktion(con):
            struktur(con)
    finally:
        con.close()
    if abgleichen not in AU.AKTUALISIERER:
        AU.AKTUALISIERER.append(abgleichen)
    kb.PRODUZIERT = produziert


def _con():
    return dbk.verbinden(DB_PFAD)


def uid():
    return int(H["unternehmen"]())


def jetzt():
    return AU.zeitstempel()


def heute():
    return term.als_tag(AU.heute())


def struktur(con):
    """Additiv und beliebig oft ausführbar."""
    con.execute("""CREATE TABLE IF NOT EXISTS prod_aufgaben (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, bestellung_id INTEGER NOT NULL,
        schluessel TEXT NOT NULL, art TEXT NOT NULL, typ TEXT NOT NULL, faellig TEXT NOT NULL, auto_faellig TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'offen', manuell_verschoben INTEGER NOT NULL DEFAULT 0, details TEXT, details_neu TEXT, fingerprint TEXT,
        konflikt TEXT NOT NULL DEFAULT '', konflikt_zeit TEXT, standort TEXT, auto_storniert INTEGER NOT NULL DEFAULT 0,
        erstellt_am TEXT NOT NULL, geaendert_am TEXT, erledigt_am TEXT, erledigt_von_id TEXT, erledigt_von TEXT, erledigt_standort TEXT,
        UNIQUE(unternehmen_id, bestellung_id, schluessel))""")
    con.execute("CREATE INDEX IF NOT EXISTS prod_faellig ON prod_aufgaben(unternehmen_id, faellig, status)")
    con.execute("""CREATE TABLE IF NOT EXISTS prod_verlauf (
        id INTEGER PRIMARY KEY AUTOINCREMENT, aufgabe_id INTEGER NOT NULL, zeit TEXT NOT NULL, art TEXT NOT NULL,
        wer TEXT, wer_id TEXT, standort TEXT, vorher TEXT, nachher TEXT, bemerkung TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS prod_verlauf_a ON prod_verlauf(aufgabe_id)")
    con.execute("""CREATE TABLE IF NOT EXISTS prod_meta (
        unternehmen_id INTEGER NOT NULL, schluessel TEXT NOT NULL, wert TEXT, PRIMARY KEY (unternehmen_id, schluessel))""")
    con.execute("""CREATE TABLE IF NOT EXISTS prod_uebernommen (
        unternehmen_id INTEGER NOT NULL, bestellung_id INTEGER NOT NULL, am TEXT NOT NULL, wer TEXT, PRIMARY KEY (unternehmen_id, bestellung_id))""")
    # Verknüpfung zu den Aufträgen des alten Produktionsplans (Einstellungen je Standort): nachvollziehbar, nie doppelt
    con.execute("""CREATE TABLE IF NOT EXISTS prod_alt_verknuepfung (
        unternehmen_id INTEGER NOT NULL, alt_id TEXT NOT NULL, alt_standort TEXT NOT NULL, aufgabe_id INTEGER NOT NULL,
        am TEXT NOT NULL, wer TEXT, alt_stand TEXT, PRIMARY KEY (unternehmen_id, alt_id))""")
    # Tatsächliche Rückgaben von Mietgeräten – die Buchung (shop_reservierungen) bleibt unverändert
    con.execute("""CREATE TABLE IF NOT EXISTS prod_rueckgaben (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL, bestellnummer TEXT NOT NULL, geraet TEXT NOT NULL DEFAULT '',
        soll TEXT, zurueck_am TEXT NOT NULL, wer TEXT, wer_id TEXT, standort TEXT, notiz TEXT, storniert_am TEXT, storniert_von TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS prod_rueck_b ON prod_rueckgaben(unternehmen_id, bestellnummer)")
    _alte_konflikte_aufloesen(con)
    # Ab diesem Zeitpunkt eingehende Aufträge werden automatisch geplant; ältere Aufträge nur nach kontrollierter Übernahme
    con.execute("INSERT OR IGNORE INTO prod_meta (unternehmen_id, schluessel, wert) VALUES (1, 'automatik_ab', ?)", (AU.zeitstempel(),))


def _alte_konflikte_aufloesen(con):
    """Aufgaben aus der Zeit der „Konflikt“-Schilder: geänderte Auftragsdaten übernehmen, Schild durch den Hinweistext ersetzen oder entfernen.
    Beliebig oft ausführbar; der alte Text bleibt im Verlauf."""
    for t in con.execute("SELECT * FROM prod_aufgaben WHERE details_neu IS NOT NULL OR (instr(konflikt, 'prüfen')>0 AND substr(konflikt, 1, ?)!=?)", (len(H_GEAENDERT), H_GEAENDERT)).fetchall():
        alt_text, hinweis = t["konflikt"], ""
        alt, neu = json.loads(t["details"] or "{}"), json.loads(t["details_neu"] or "null")
        if alt_text and t["status"] == "fertig":
            grund = next((g for g in H_WEG if alt_text.startswith(g)), "")
            hinweis = grund + H_WEG_ENDE if grund else _hinweis_geaendert("", alt, neu) if neu else ""
        elif alt_text and t["manuell_verschoben"] and t["status"] in ("offen", "in_arbeit"):
            hinweis = _hand_hinweis(t["faellig"], t["auto_faellig"], (neu or alt).get("abholdatum") or "")
            if hinweis is None:                            # läge nach der Abholung: es gilt der berechnete Tag
                hinweis = ""
                con.execute("UPDATE prod_aufgaben SET faellig=auto_faellig, manuell_verschoben=0 WHERE id=?", (t["id"],))
                _log(con, t["id"], "termin_automatisch", vorher=t["faellig"], nachher=t["auto_faellig"], bemerkung="Der von Hand gewählte Tag lag nach der Abholung")
        con.execute("UPDATE prod_aufgaben SET details=?, details_neu=NULL, konflikt=?, konflikt_zeit=? WHERE id=?",
                    (json.dumps(neu, ensure_ascii=False) if neu else t["details"], hinweis, t["konflikt_zeit"] if hinweis else None, t["id"]))
        if alt_text:
            _log(con, t["id"], "hinweis_umgestellt", vorher=alt_text, nachher=hinweis, bemerkung="Bestätigung in der Produktion entfällt")


def automatik_ab(con, u):
    z = con.execute("SELECT wert FROM prod_meta WHERE unternehmen_id=? AND schluessel='automatik_ab'", (u,)).fetchone()
    if not z:
        with dbk.transaktion(con):
            con.execute("INSERT OR IGNORE INTO prod_meta (unternehmen_id, schluessel, wert) VALUES (?, 'automatik_ab', ?)", (u, jetzt()))
        return jetzt()
    return z["wert"]


# ------------------------------------------------------------------ Regeln (eine Quelle: Shop-Regeln)

def regeln(con, u, vorschlag=None):
    """{tage, vorlauf{art}, ausnahmen{art:(frei,zusatz)}}. ``vorschlag`` überschreibt Tage/Vorlauf (für die Vorschau)."""
    ops = H.get("onlineshop")
    if ops is not None:
        r = ops.produktionsregeln(con, u)
    else:
        r = {"tage": term.STANDARD_PRODUKTIONSTAGE, "vorlauf": dict(term.STANDARD_VORLAUF), "ausnahmen": {a: (set(), set()) for a, _ in term.ARTEN}}
    if vorschlag:
        if vorschlag.get("tage") is not None:
            r["tage"] = tuple(sorted(vorschlag["tage"]))
        if vorschlag.get("vorlauf"):
            r["vorlauf"] = {**r["vorlauf"], **vorschlag["vorlauf"]}
    return r


def _vorlauf(con, u, regel, art, posten):
    """Vorlauf des Produkts, sonst der Standard der Art. Gesucht wird nach den Produktnummern der Bestellung, erst ohne diese nach dem Namen."""
    ops = H.get("onlineshop")
    abweichung = None
    if ops is not None:
        try:
            felder = posten.keys()
            for feld, spalte in (("shop_produkt_id", "id"), ("wp_produkt_id", "wp_id"), ("produkt", "name")):
                if feld in felder and posten[feld]:
                    z = con.execute(f"SELECT vorlauf_tage FROM shop_produkte WHERE unternehmen_id=? AND {spalte}=? AND art=? LIMIT 1", (u, posten[feld], art)).fetchone()
                    if z:
                        abweichung = z["vorlauf_tage"]
                        break
        except Exception:
            abweichung = None
    return term.vorlauf_tage(art, abweichung, regel["vorlauf"])


def herstellungstag(abholtag, art, vorlauf, regel):
    frei, zusatz = regel["ausnahmen"].get(art, (set(), set()))
    return term.produktionstag_fuer(abholtag, vorlauf, regel["tage"], frei, zusatz)


# ------------------------------------------------------------------ Produktart je Posten

def erkenne_art(p, quelle):
    """-> (art oder None, sicherheit). sicherheit: 'kennung' (strukturierte Angabe), 'quelle', 'name' (aus dem Namen geraten) oder 'unklar'.
    ``art`` None + 'kennung' bedeutet: ausdrücklich keine Produktionsware (Eisschale, Ware)."""
    k = (p["produktart"] or "").strip().lower() if "produktart" in p.keys() else ""
    if k in PLAN_ARTEN:
        return k, "kennung"
    if k in (term.ART_SONSTIGES, "sonstiges", "ware", "eisschale"):
        return None, "kennung"
    if quelle == "reservierung":
        return term.ART_VITRINE, "quelle"
    if quelle == "eistonne":
        return term.ART_TONNE, "quelle"
    name = (p["produkt"] or "").lower()
    for wort, art in SCHLUESSELWOERTER:
        if wort in name:
            return art, "name"
    return None, "unklar"


def _gruppen(variante):
    teile = []
    for t in [x.strip() for x in str(variante or "").split("·") if x.strip()]:
        if ":" in t:
            g, w = t.split(":", 1)
            teile.append((g.strip(), w.strip()))
        else:
            teile.append(("", t))
    return teile


def _ohne_preise(text):
    t = str(text or "").strip()
    return "" if re.search(r"€|rabatt|preis", t, re.I) else t


def _geraete(con, u, bestellnummer):
    if not con.execute("SELECT name FROM sqlite_master WHERE name='shop_reservierungen'").fetchone():
        return []
    return [{"geraet": z["name"], "groesse": z["groesse"], "abholung": z["beginn"].replace("T", " "), "rueckgabe": z["ende"].replace("T", " ")} for z in con.execute(
        "SELECT g.name, g.groesse, r.beginn, r.ende FROM shop_reservierungen r JOIN shop_geraete g ON g.id=r.geraet_id "
        "JOIN shop_bestellungen b ON b.id=r.bestellung_id WHERE b.bestellnummer=? AND b.unternehmen_id=? AND r.status='reserviert' ORDER BY r.beginn, g.name",
        (bestellnummer, u)).fetchall()]


def _tag(p, b):
    """Abholtag eines Postens: der eigene, sonst der des Auftrags."""
    return p["abholdatum"] or b["abholdatum"] or ""


def _letzter_tag(b, posten):
    return term.als_tag(max([b["abholdatum"] or ""] + [_tag(p, b) for p in posten]))


def _details(con, u, b, p, art, sicherheit, nr):
    gr = _gruppen(p["variante"])
    d = {"bestellnummer": b["bestellnummer"], "kunde": b["kunde_name"] or "", "art": art, "produkt": p["produkt"], "menge": p["menge"],
         "gruppen": gr, "sonderwunsch": _ohne_preise(p["hinweis"]), "auftragsnotiz": _ohne_preise(b["kundennotiz"]),
         "abholdatum": _tag(p, b), "abholzeit": b["abholzeit"] or "", "standort": b["standort"] or "", "laufnummer": nr,
         "erkannt_aus": {"kennung": "", "quelle": "Quelle des Auftrags", "name": "Produktname (bitte prüfen)"}.get(sicherheit, "")}
    if art == term.ART_VITRINE:
        d["rueckgabe"] = b["rueckgabe"] or ""
        d["geraete"] = _geraete(con, u, b["bestellnummer"])
        m = [w for g, w in gr if re.search(r"miettag", w, re.I)]
        d["mietdauer"] = m[0] if m else ""
    elif art == term.ART_TONNE and b["rueckgabe"]:
        d["rueckgabe"] = b["rueckgabe"]
    return d


def _fp(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:24]


# ------------------------------------------------------------------ Gewünschter Zustand eines Auftrags

def gewuenscht(con, u, b, posten, regel):
    """-> (Liste {schluessel, art, typ, faellig, details, vorlauf}, Probleme[Text]). Reine Berechnung, schreibt nichts."""
    aufgaben, probleme, zaehler = [], [], {}
    for p in posten:
        abhol = term.als_tag(_tag(p, b))
        art, sicher = erkenne_art(p, b["quelle"])
        if sicher == "unklar":
            probleme.append(f"Posten „{p['produkt']}“: Produktart nicht erkennbar (bitte zuordnen).")
            continue
        if art is None:
            continue
        n = zaehler[art] = zaehler.get(art, 0) + 1
        if not abhol:
            probleme.append("Es fehlt ein Abholdatum – Termine können nicht berechnet werden.")
            continue
        vorlauf = _vorlauf(con, u, regel, art, p)
        d = _details(con, u, b, p, art, sicher, n)
        auto = herstellungstag(abhol, art, vorlauf, regel)
        aufgaben.append({"schluessel": f"{art}:herstellung:{n}", "art": art, "typ": "herstellung", "faellig": auto.isoformat(), "details": d, "vorlauf": vorlauf})
        if art == term.ART_TORTE:
            aufgaben.append({"schluessel": f"{art}:dekoration:{n}", "art": art, "typ": "dekoration", "faellig": abhol.isoformat(), "details": d, "vorlauf": 0})
    return aufgaben, sorted(set(probleme))


def _posten_laden(con, bestell_id):
    return con.execute("SELECT * FROM kb_posten WHERE bestellung_id=? ORDER BY id", (bestell_id,)).fetchall()


def _log(con, aufgabe_id, art, wer="System", wer_id="", standort="", vorher=None, nachher=None, bemerkung=""):
    con.execute("INSERT INTO prod_verlauf (aufgabe_id, zeit, art, wer, wer_id, standort, vorher, nachher, bemerkung) VALUES (?,?,?,?,?,?,?,?,?)",
                (aufgabe_id, jetzt(), art, wer, wer_id, standort,
                 json.dumps(vorher, ensure_ascii=False) if isinstance(vorher, (dict, list)) else vorher,
                 json.dumps(nachher, ensure_ascii=False) if isinstance(nachher, (dict, list)) else nachher, bemerkung))


def _geaendert(alt, neu):
    felder = []
    for k in sorted(set(alt) | set(neu)):
        if alt.get(k) != neu.get(k):
            felder.append(k)
    return felder


H_GEAENDERT = "Nach Fertigstellung geändert: "
H_WEG = ("Auftrag wurde gelöscht", "Auftrag storniert", "Posten nicht mehr im Auftrag")
H_WEG_ENDE = " (war schon fertig)"
H_TAG = "Von Hand verschoben, berechnet wäre "


def _hand_hinweis(gewaehlt, berechnet, abholung):
    """Von Hand gewählter Tag bei geändertem berechneten Tag: -> Hinweistext, oder None, wenn der gewählte Tag nach der Abholung läge."""
    if abholung and gewaehlt > abholung:
        return None
    tag = term.als_tag(berechnet)
    return f"{H_TAG}{term.WOCHENTAGE[tag.weekday()]}, {tag.day:02d}.{tag.month:02d}." if berechnet != gewaehlt else ""


def _hinweis_geaendert(bisher, alt, neu):
    """Kurzer Text, was sich an einer fertigen Aufgabe für die Herstellung geändert hat (Produkt, Menge, Sorte/Größe, Wünsche, Gerät).
    Uhrzeit, Abholtag und Abholort stehen ohnehin an der Aufgabe und brauchen keinen Hinweis."""
    teile = []
    if alt.get("produkt") != neu.get("produkt"):
        teile.append(f'{alt.get("produkt") or "–"} → {neu.get("produkt") or "–"}')
    if float(alt.get("menge") or 1) != float(neu.get("menge") or 1):
        teile.append(f'Menge {float(alt.get("menge") or 1):g} → {float(neu.get("menge") or 1):g}')

    def gruppen(d):
        g = {}
        for name, wert in d.get("gruppen") or []:
            g.setdefault(name or "Ausführung", []).append(str(wert))
        return {k: ", ".join(v) for k, v in g.items()}
    ga, gn = gruppen(alt), gruppen(neu)
    teile += [f'{k} {ga.get(k) or "–"} → {gn.get(k) or "–"}' for k in dict.fromkeys([*ga, *gn]) if ga.get(k) != gn.get(k)]
    teile += [name for feld, name in (("sonderwunsch", "Sonderwunsch"), ("auftragsnotiz", "Notiz im Auftrag"), ("geraete", "Mietgerät")) if (alt.get(feld) or "") != (neu.get(feld) or "")]
    if not teile:
        return bisher
    vorher = [x for x in bisher[len(H_GEAENDERT):].split(" · ") if x not in teile] if bisher.startswith(H_GEAENDERT) else []
    return (H_GEAENDERT + " · ".join(vorher + teile))[:400]


# ------------------------------------------------------------------ Abgleich (wiederholbar)

def abgleichen(bestell_id, unternehmen_id=None, heute_tag=None):
    """Bringt die Produktionsaufgaben eines Auftrags auf den gewünschten Stand. Wiederholbar; ändert nur Abweichungen.
    -> Zahlen {neu, aktualisiert, storniert, wieder_offen}"""
    u = int(unternehmen_id or uid())
    heute_t = term.als_tag(heute_tag) if heute_tag else heute()
    z = {"neu": 0, "aktualisiert": 0, "storniert": 0, "wieder_offen": 0}
    con = _con()
    try:
        with dbk.transaktion(con):
            b = con.execute("SELECT * FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bestell_id, u)).fetchone()
            bestehend = {t["schluessel"]: t for t in con.execute("SELECT * FROM prod_aufgaben WHERE unternehmen_id=? AND bestellung_id=?", (u, bestell_id)).fetchall()}
            if b is None:                              # Auftrag gelöscht
                for t in bestehend.values():
                    _auftrag_weg(con, t, "Auftrag wurde gelöscht", z)
                return z
            if b["storniert"]:
                for t in bestehend.values():
                    _auftrag_weg(con, t, "Auftrag storniert", z)
                return z
            regel = regeln(con, u)
            posten = _posten_laden(con, bestell_id)
            wunsch, _ = gewuenscht(con, u, b, posten, regel)
            wunsch = {w["schluessel"]: w for w in wunsch}
            darf_neu = False
            if b["status"] != "erledigt" and _letzter_tag(b, posten) and _letzter_tag(b, posten) >= heute_t:
                uebernommen = con.execute("SELECT 1 FROM prod_uebernommen WHERE unternehmen_id=? AND bestellung_id=?", (u, bestell_id)).fetchone()
                darf_neu = bool(bestehend) or bool(uebernommen) or (b["eingegangen_am"] or "") >= automatik_ab(con, u)
            for schl, w in wunsch.items():
                t = bestehend.get(schl)
                if t is None:
                    if not darf_neu:
                        continue
                    _anlegen(con, u, b, w, z)
                else:
                    _angleichen(con, t, w, z)
            for schl, t in bestehend.items():
                if schl not in wunsch:
                    _auftrag_weg(con, t, "Posten nicht mehr im Auftrag", z)
            if b["status"] == "erledigt":
                pass
        return z
    finally:
        con.close()


def _anlegen(con, u, b, w, z):
    d = w["details"]
    cur = con.execute("INSERT INTO prod_aufgaben (unternehmen_id, bestellung_id, schluessel, art, typ, faellig, auto_faellig, details, fingerprint, standort, erstellt_am, geaendert_am) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      (u, b["id"], w["schluessel"], w["art"], w["typ"], w["faellig"], w["faellig"], json.dumps(d, ensure_ascii=False, default=str), _fp(d),
                       b["standort"] or "", jetzt(), jetzt()))
    _log(con, cur.lastrowid, "angelegt", nachher={"faellig": w["faellig"]}, bemerkung="Automatisch aus dem Kundenauftrag")
    z["neu"] += 1


def _auftrag_weg(con, t, grund, z):
    if t["status"] == "storniert":
        return
    if t["status"] == "fertig":
        if not t["konflikt"].startswith(grund):
            con.execute("UPDATE prod_aufgaben SET konflikt=?, konflikt_zeit=?, geaendert_am=? WHERE id=?",
                        (grund + H_WEG_ENDE, jetzt(), jetzt(), t["id"]))
            _log(con, t["id"], "nach_fertig", nachher=grund)
        return
    con.execute("UPDATE prod_aufgaben SET status='storniert', auto_storniert=1, geaendert_am=? WHERE id=?", (jetzt(), t["id"]))
    _log(con, t["id"], "storniert_automatisch", vorher=t["status"], nachher="storniert", bemerkung=grund)
    z["storniert"] += 1


def _angleichen(con, t, w, z):
    sets, args = {}, {}
    alt_d = json.loads(t["details"] or "{}")
    neu_d = json.loads(json.dumps(w["details"], default=str, ensure_ascii=False))
    fp = _fp(w["details"])
    geaendert = _geaendert(alt_d, neu_d) if fp != t["fingerprint"] else []
    status = t["status"]
    if status == "storniert":
        if t["auto_storniert"]:
            status = "offen"
            sets["status"], sets["auto_storniert"] = "offen", 0
            _log(con, t["id"], "wieder_offen", vorher="storniert", nachher="offen", bemerkung="Auftrag wieder gültig")
            z["wieder_offen"] += 1
        else:
            return                                        # bewusst storniert: bleibt so
    if status in ("offen", "in_arbeit"):
        if geaendert:
            sets["details"], sets["fingerprint"], sets["details_neu"] = json.dumps(neu_d, ensure_ascii=False), fp, None
            _log(con, t["id"], "auftrag_geaendert", wer="System", vorher={k: alt_d.get(k) for k in geaendert}, nachher={k: neu_d.get(k) for k in geaendert}, bemerkung="Aus genehmigter Änderung oder Import")
            z["aktualisiert"] += 1
        if w["faellig"] != t["auto_faellig"]:
            sets["auto_faellig"] = w["faellig"]
            hinweis = _hand_hinweis(t["faellig"], w["faellig"], neu_d.get("abholdatum") or "") if t["manuell_verschoben"] else None
            if hinweis is not None:                        # der von Hand gewählte Tag bleibt
                sets["konflikt"], sets["konflikt_zeit"] = hinweis, jetzt() if hinweis else None
                _log(con, t["id"], "termin_automatisch", nachher="Berechneter Termin: " + w["faellig"], bemerkung="von Hand gewählter Tag bleibt")
            else:
                sets["faellig"], sets["manuell_verschoben"] = w["faellig"], 0
                if t["konflikt"].startswith(H_TAG):
                    sets["konflikt"], sets["konflikt_zeit"] = "", None
                _log(con, t["id"], "termin_automatisch", vorher=t["faellig"], nachher=w["faellig"],
                     bemerkung="Der von Hand gewählte Tag lag nach der Abholung" if t["manuell_verschoben"] else "")
                z["aktualisiert"] += 1
    else:                                                  # fertig bleibt fertig; die Angaben werden übernommen
        hinweis = "" if t["konflikt"].endswith(H_WEG_ENDE) else t["konflikt"]      # Auftrag oder Posten ist wieder da
        if w["faellig"] != t["auto_faellig"]:
            sets["auto_faellig"] = w["faellig"]            # der Tag im Plan bleibt; erst beim Wiederöffnen gilt der neue
        if geaendert:
            sets["details"], sets["fingerprint"], sets["details_neu"] = json.dumps(neu_d, ensure_ascii=False), fp, None
            hinweis = _hinweis_geaendert(hinweis, alt_d, neu_d)
            _log(con, t["id"], "nach_fertig", vorher={k: alt_d.get(k) for k in geaendert}, nachher={k: neu_d.get(k) for k in geaendert}, bemerkung="Übernommen, Aufgabe bleibt fertig")
            z["aktualisiert"] += 1
        if hinweis != t["konflikt"]:
            sets["konflikt"], sets["konflikt_zeit"] = hinweis, jetzt() if hinweis else None
    if t["standort"] != (neu_d.get("standort") or ""):
        sets["standort"] = neu_d.get("standort") or ""
    if sets:
        sets["geaendert_am"] = jetzt()
        con.execute("UPDATE prod_aufgaben SET " + ", ".join(f"{k}=?" for k in sets) + " WHERE id=?", list(sets.values()) + [t["id"]])


# ------------------------------------------------------------------ Lesen

def _fertig_machen(z, heute_t):
    d = dict(z)
    d["details"] = json.loads(z["details"] or "{}")
    d["details_neu"] = json.loads(z["details_neu"]) if z["details_neu"] else None
    d["status_name"] = STATUS_NAMEN.get(z["status"], z["status"])
    d["typ_name"] = TYP_NAMEN.get(z["typ"], z["typ"])
    d["art_name"] = ART_MANUELL_NAMEN.get(z["art"]) or term.ART_NAMEN.get(z["art"], z["art"])
    d["manuell"] = z["bestellung_id"] == 0
    d["ueberfaellig"] = z["status"] in ("offen", "in_arbeit") and bool(term.als_tag(z["faellig"])) and term.als_tag(z["faellig"]) < heute_t
    return d


def zeitraum(name, bezug=None):
    h = term.als_tag(bezug) if bezug else heute()
    montag = h - timedelta(days=h.weekday())
    return {"heute": (h, h), "morgen": (h + timedelta(days=1), h + timedelta(days=1)),
            "woche": (montag, montag + timedelta(days=6)), "naechste_woche": (montag + timedelta(days=7), montag + timedelta(days=13))}.get(name)


def _manuelle_arten(standort):
    """Welche manuell angelegten Aufgaben (ohne Auftrag) ein Standortgerät zusätzlich sieht – wie im alten Produktionsplan:
    der Standort „Produktion“ alle Bereiche, Schwarzenbek Eistorten und Eisvitrinen, alle anderen keine."""
    f = H.get("manuelle_arten")
    return set(f(standort[0]) or ()) if f else set()


def _standort_klausel(standort):
    namen = sorted({str(standort[0]).lower(), str(standort[1]).lower()})
    klausel = "lower(standort) IN (%s)" % ",".join("?" * len(namen))
    arten = sorted(_manuelle_arten(standort))
    if arten:
        klausel = f"({klausel} OR (bestellung_id=0 AND art IN ({','.join('?' * len(arten))})))"
    return klausel, namen + arten


def _standort_darf(t, standort):
    if str(t["standort"] or "").lower() in {str(standort[0]).lower(), str(standort[1]).lower()}:
        return True
    return t["bestellung_id"] == 0 and t["art"] in _manuelle_arten(standort)


def aufgaben(filter=None, standort=None):
    """Produktionsaufgaben. ``standort`` (id, Name) schränkt auf einen Standort ein (Standortbereich). Überfällige und noch offene
    Aufgaben vor dem gewählten Zeitraum werden mit ausgegeben, wenn ``mit_ueberfaelligen`` gesetzt ist."""
    f = filter or {}
    h = heute()
    sql, par = "SELECT * FROM prod_aufgaben WHERE unternehmen_id=?", [uid()]
    if f.get("art"):
        sql += " AND art=?"; par.append(f["art"])
    if f.get("typ"):
        sql += " AND typ=?"; par.append(f["typ"])
    if f.get("standort"):
        sql += " AND standort=?"; par.append(f["standort"])
    if standort:
        klausel, args = _standort_klausel(standort)
        sql += " AND " + klausel; par += args
    st = f.get("status")
    if st == "ueberfaellig":
        sql += " AND status IN ('offen','in_arbeit') AND faellig<?"; par.append(h.isoformat())
    elif st == "aktiv":
        sql += " AND status IN ('offen','in_arbeit')"
    elif st:
        sql += " AND status=?"; par.append(st)
    von, bis = None, None
    zr = zeitraum(f.get("zeitraum") or "", None)
    if zr:
        von, bis = zr
    elif f.get("von") or f.get("bis"):
        von, bis = term.als_tag(f.get("von")), term.als_tag(f.get("bis"))
    if von or bis:
        teil, args = [], []
        if von:
            teil.append("faellig>=?"); args.append(von.isoformat())
        if bis:
            teil.append("faellig<=?"); args.append(bis.isoformat())
        zeit = "(" + " AND ".join(teil) + ")"
        if f.get("mit_ueberfaelligen"):
            zeit = "(" + zeit + " OR (status IN ('offen','in_arbeit') AND faellig<?))"; args.append(h.isoformat())
        sql += " AND " + zeit
        par += args
    con = _con()
    try:
        liste = [_fertig_machen(z, h) for z in con.execute(sql + " ORDER BY faellig, art, typ, id LIMIT 1000", par).fetchall()]
    finally:
        con.close()
    return liste


def arbeitstage(von, bis):
    """{Tag: True/False} – an welchen Tagen nach den Regeln (für mindestens eine Produktart) produziert wird. Nur lesend, für den Wochenplan."""
    con = _con()
    try:
        r = regeln(con, uid())
    finally:
        con.close()
    leer = (set(), set())
    return {t: any(term.ist_produktionstag(t, r["tage"], *r["ausnahmen"].get(a, leer)) for a in PLAN_ARTEN)
            for t in (von + timedelta(days=i) for i in range((bis - von).days + 1))}


def naechster_arbeitstag(t):
    """Der nächste Produktionstag nach dem Termin der Aufgabe (frühestens morgen) – leer, wenn er nach der Abholung läge."""
    ab = max(heute(), term.als_tag(t["faellig"]) or heute())
    con = _con()
    try:
        r = regeln(con, uid())
    finally:
        con.close()
    frei, zusatz = r["ausnahmen"].get(t["art"], (set(), set()))
    ende = term.als_tag(t["details"].get("abholdatum"))
    for i in range(1, 60):
        tag = ab + timedelta(days=i)
        if term.ist_produktionstag(tag, r["tage"], frei, zusatz):
            return tag if not ende or tag <= ende else None
    return None


def aufgabe(aufgabe_id, standort=None):
    con = _con()
    try:
        z = con.execute("SELECT * FROM prod_aufgaben WHERE id=? AND unternehmen_id=?", (aufgabe_id, uid())).fetchone()
    finally:
        con.close()
    if not z:
        return None
    d = _fertig_machen(z, heute())
    if standort and not _standort_darf(d, standort):
        return None
    return d


def verlauf(aufgabe_id):
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT v.* FROM prod_verlauf v JOIN prod_aufgaben a ON a.id=v.aufgabe_id WHERE v.aufgabe_id=? AND a.unternehmen_id=? ORDER BY v.id", (aufgabe_id, uid())).fetchall()]
    finally:
        con.close()


def aufgaben_zum_auftrag(bestell_id):
    con = _con()
    try:
        h = heute()
        return [_fertig_machen(z, h) for z in con.execute("SELECT * FROM prod_aufgaben WHERE unternehmen_id=? AND bestellung_id=? ORDER BY faellig, id", (uid(), bestell_id)).fetchall()]
    finally:
        con.close()


def produziert(con, auftraege):
    """-> Nummern der Aufträge, deren Produktion abgeschlossen ist: mindestens eine Aufgabe, alle fertig (stornierte zählen nicht)
    und kein Posten, dessen Produktart noch zugeordnet werden muss. Wird eine Aufgabe wieder geöffnet, fällt der Auftrag heraus."""
    fertig = {z[0] for z in con.execute("SELECT bestellung_id FROM prod_aufgaben WHERE unternehmen_id=? AND bestellung_id>0 AND status!='storniert' "
                                        "GROUP BY bestellung_id HAVING SUM(status!='fertig')=0", (uid(),)).fetchall()}
    return {a["id"] for a in auftraege if a["id"] in fertig and all(erkenne_art(p, a["quelle"])[1] != "unklar" for p in a["posten"])}


# ------------------------------------------------------------------ Bearbeiten (Verwaltung, Standort, Produktion)

def _person(pin, standort_id):
    person, fehler, _ = H["pin_zuordnen"](pin, standort_id)
    if not person:
        raise Fehler(fehler or "Die PIN stimmt nicht.")
    return person


def status_setzen(aufgabe_id, neuer_status, wer, pin="", standort=None, erlaube_zuruecksetzen=True):
    """Status ändern. Mit PIN: Mitarbeiter-ID, Zeit und Standort werden festgehalten (gemeinsam genutztes Standortgerät).
    ``standort`` = (id, Name) des Standortgeräts. Ohne Standort (Verwaltung) ist die PIN freiwillig."""
    if neuer_status not in STATUS_NAMEN:
        raise Fehler("Unbekannter Status.")
    t = aufgabe(aufgabe_id, standort)
    if not t:
        raise Fehler("Diese Aufgabe gibt es nicht.")
    person = None
    if pin or standort:
        person = _person(pin, standort[0] if standort else "")
    if standort and neuer_status in ("storniert",):
        raise Fehler("Dieser Status ist der Verwaltung vorbehalten.")
    if standort and t["status"] in ("fertig", "storniert") and neuer_status != t["status"]:
        raise Fehler("Eine abgeschlossene Aufgabe kann nur die Verwaltung wieder öffnen.")
    if t["status"] == neuer_status:
        raise Fehler("Die Aufgabe hat diesen Status bereits.")
    wer_name = person["name"] if person else wer
    wer_id = person["id"] if person else ""
    sname = standort[1] if standort else ""
    con = _con()
    try:
        with dbk.transaktion(con):
            n = con.execute("UPDATE prod_aufgaben SET status=?, geaendert_am=?, auto_storniert=0, "
                            "erledigt_am=?, erledigt_von_id=?, erledigt_von=?, erledigt_standort=? WHERE id=? AND unternehmen_id=? AND status=?",
                            (neuer_status, jetzt(), jetzt() if neuer_status == "fertig" else None, wer_id if neuer_status == "fertig" else None,
                             wer_name if neuer_status == "fertig" else None, sname if neuer_status == "fertig" else None, aufgabe_id, uid(), t["status"])).rowcount
            if n != 1:
                raise Fehler("Die Aufgabe wurde gerade von jemand anderem geändert. Bitte neu laden.")
            if neuer_status == "fertig":                   # mit dem neuen Fertigmelden ist der Hinweis erledigt
                con.execute("UPDATE prod_aufgaben SET konflikt='', konflikt_zeit=NULL WHERE id=?", (aufgabe_id,))
            elif t["status"] == "fertig" and t["bestellung_id"] and not t["manuell_verschoben"]:      # wieder geöffnet: es gilt der aktuelle Termin
                con.execute("UPDATE prod_aufgaben SET faellig=auto_faellig WHERE id=?", (aufgabe_id,))
            _log(con, aufgabe_id, "status", wer_name, wer_id, sname, vorher=t["status"], nachher=neuer_status)
    finally:
        con.close()
    return f"Status: {STATUS_NAMEN[neuer_status]}."


def verschieben(aufgabe_id, neues_datum, wer, grund=""):
    tag = term.als_tag(neues_datum)
    if not tag or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(neues_datum).strip()):
        raise Fehler("Bitte das Datum als Jahr-Monat-Tag angeben (2026-12-22).")
    t = aufgabe(aufgabe_id)
    if not t:
        raise Fehler("Diese Aufgabe gibt es nicht.")
    if t["status"] in ("fertig", "storniert"):
        raise Fehler("Eine abgeschlossene oder stornierte Aufgabe wird nicht verschoben.")
    con = _con()
    try:
        with dbk.transaktion(con):
            if t["bestellung_id"] == 0:      # manuelle Aufgabe: es gibt keinen berechneten Termin
                con.execute("UPDATE prod_aufgaben SET faellig=?, auto_faellig=?, geaendert_am=? WHERE id=? AND unternehmen_id=?", (tag.isoformat(), tag.isoformat(), jetzt(), aufgabe_id, uid()))
            else:
                con.execute("UPDATE prod_aufgaben SET faellig=?, manuell_verschoben=1, konflikt=CASE WHEN substr(konflikt,1,%d)='%s' THEN '' ELSE konflikt END, geaendert_am=? WHERE id=? AND unternehmen_id=?" % (len(H_TAG), H_TAG), (tag.isoformat(), jetzt(), aufgabe_id, uid()))
            _log(con, aufgabe_id, "verschoben", wer, vorher=t["faellig"], nachher=tag.isoformat(), bemerkung=grund)
    finally:
        con.close()
    return "Termin verschoben (als manuell verschoben gekennzeichnet)."


def automatisch_zuruecksetzen(aufgabe_id, wer):
    t = aufgabe(aufgabe_id)
    if not t or t["status"] in ("fertig", "storniert"):
        raise Fehler("Diese Aufgabe kann nicht zurückgesetzt werden.")
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE prod_aufgaben SET faellig=auto_faellig, manuell_verschoben=0, konflikt=CASE WHEN substr(konflikt,1,%d)='%s' THEN '' ELSE konflikt END, geaendert_am=? WHERE id=? AND unternehmen_id=?" % (len(H_TAG), H_TAG), (jetzt(), aufgabe_id, uid()))
            _log(con, aufgabe_id, "automatisch_zurueck", wer, vorher=t["faellig"], nachher=t["auto_faellig"])
    finally:
        con.close()
    return "Wieder der berechnete Termin."


def posten_art_setzen(posten_id, art, wer):
    """Manuelle Zuordnung der Produktart eines (Alt-)Postens. Schützt den Auftrag vor Überschreiben durch erneuten Import."""
    if art not in PLAN_ARTEN and art != term.ART_SONSTIGES:
        raise Fehler("Unbekannte Produktart.")
    con = _con()
    try:
        with dbk.transaktion(con):
            p = con.execute("SELECT p.id, p.bestellung_id, p.produkt FROM kb_posten p JOIN kb_bestellungen b ON b.id=p.bestellung_id WHERE p.id=? AND b.unternehmen_id=?", (posten_id, uid())).fetchone()
            if not p:
                raise Fehler("Diesen Posten gibt es nicht.")
            con.execute("UPDATE kb_posten SET produktart=? WHERE id=?", (art, posten_id))
            con.execute("UPDATE kb_bestellungen SET sync_geschuetzt=1 WHERE id=?", (p["bestellung_id"],))
            AU.verlauf_schreiben(p["bestellung_id"], "produktart", wer, nachher=f"{p['produkt']}: {art}", con=con)
            AU.aktualisierung_anfordern(con, p["bestellung_id"], "produktart", uid())
        bid = p["bestellung_id"]
    finally:
        con.close()
    AU.aktualisierung_verarbeiten(bestell_id=bid)
    return "Produktart gespeichert."


# ------------------------------------------------------------------ Regeländerung: Vorschau und Anpassung

def abweichungen(vorschlag=None):
    """Offene, automatisch geplante Aufgaben, deren berechneter Termin von den (vorgeschlagenen) Regeln abweicht.
    Abgeschlossene und manuell verschobene Aufgaben werden nie angetastet (nur gemeldet). -> Liste"""
    u, h = uid(), heute()
    con = _con()
    try:
        regel = regeln(con, u, vorschlag)
        ergebnis = []
        for t in con.execute("SELECT * FROM prod_aufgaben WHERE unternehmen_id=? AND bestellung_id>0 AND status IN ('offen','in_arbeit')", (u,)).fetchall():
            b = con.execute("SELECT * FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (t["bestellung_id"], u)).fetchone()
            if not b or b["storniert"]:
                continue
            wunsch, _ = gewuenscht(con, u, b, _posten_laden(con, b["id"]), regel)
            w = next((x for x in wunsch if x["schluessel"] == t["schluessel"]), None)
            if not w or w["faellig"] == t["auto_faellig"]:
                continue
            d = json.loads(t["details"] or "{}")
            ergebnis.append({"id": t["id"], "bestellnummer": b["bestellnummer"], "kunde": b["kunde_name"], "art": t["art"], "typ": t["typ"],
                             "alt": t["faellig"], "neu": w["faellig"], "manuell": bool(t["manuell_verschoben"]),
                             "vergangenheit": term.als_tag(w["faellig"]) < h, "bestell_id": b["id"], "abholdatum": d.get("abholdatum", "")})
        return ergebnis
    finally:
        con.close()


def regeln_anwenden(wer):
    """Stößt für alle offenen Aufgaben den Abgleich mit den aktuell gespeicherten Regeln an. -> Anzahl Aufträge"""
    con = _con()
    try:
        ids = [r["bestellung_id"] for r in con.execute("SELECT DISTINCT bestellung_id FROM prod_aufgaben WHERE unternehmen_id=? AND bestellung_id>0 AND status IN ('offen','in_arbeit')", (uid(),)).fetchall()]
        with dbk.transaktion(con):
            for i in ids:
                AU.aktualisierung_anfordern(con, i, "regeln", uid())
    finally:
        con.close()
    AU.aktualisierung_verarbeiten()
    return len(ids)


# ------------------------------------------------------------------ Übernahme vorhandener Aufträge

def uebernahme_vorschau():
    """Vorschau, welche vorhandenen offenen Aufträge übernommen würden. Schreibt nichts."""
    u, h = uid(), heute()
    con = _con()
    try:
        regel = regeln(con, u)
        grenze = automatik_ab(con, u)
        erkannt, ohne_wirkung, historisch = [], 0, 0
        for b in con.execute("SELECT * FROM kb_bestellungen WHERE unternehmen_id=? ORDER BY abholdatum, id", (u,)).fetchall():
            if con.execute("SELECT 1 FROM prod_aufgaben WHERE unternehmen_id=? AND bestellung_id=?", (u, b["id"])).fetchone() or \
               con.execute("SELECT 1 FROM prod_uebernommen WHERE unternehmen_id=? AND bestellung_id=?", (u, b["id"])).fetchone():
                continue
            letzter = None if b["storniert"] or b["status"] == "erledigt" else _letzter_tag(b, _posten_laden(con, b["id"]))
            if not letzter or letzter < h:
                historisch += 1
                continue
            if (b["eingegangen_am"] or "") >= grenze:
                continue                                        # neuere Aufträge plant der Abgleich selbst
            wunsch, probleme = gewuenscht(con, u, b, _posten_laden(con, b["id"]), regel)
            if not wunsch and not probleme:
                ohne_wirkung += 1
                continue
            erkannt.append({"id": b["id"], "bestellnummer": b["bestellnummer"], "kunde": b["kunde_name"], "abholdatum": b["abholdatum"], "abholzeit": b["abholzeit"],
                            "standort": b["standort"], "aufgaben": [{"typ": w["typ"], "art": w["art"], "faellig": w["faellig"], "ueberfaellig": term.als_tag(w["faellig"]) < h,
                                                                    "erkannt_aus": w["details"]["erkannt_aus"]} for w in wunsch],
                            "probleme": probleme, "posten": [dict(produkt=p["produkt"], produktart=p["produktart"], id=p["id"]) for p in _posten_laden(con, b["id"])]})
        return {"auftraege": erkannt, "ohne_wirkung": ohne_wirkung, "historisch": historisch,
                "aufgaben_gesamt": sum(len(e["aufgaben"]) for e in erkannt), "ueberfaellig": sum(1 for e in erkannt for a in e["aufgaben"] if a["ueberfaellig"]),
                "mit_problemen": sum(1 for e in erkannt if e["probleme"])}
    finally:
        con.close()


def uebernehmen(bestell_ids, wer):
    """Übernimmt die gewählten Aufträge (wiederholbar, keine Doppelungen). -> Anzahl neuer Aufgaben"""
    u = uid()
    neu = 0
    for bid in bestell_ids:
        con = _con()
        try:
            with dbk.transaktion(con):
                if not con.execute("SELECT 1 FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bid, u)).fetchone():
                    continue
                con.execute("INSERT OR IGNORE INTO prod_uebernommen (unternehmen_id, bestellung_id, am, wer) VALUES (?,?,?,?)", (u, bid, jetzt(), wer))
        finally:
            con.close()
        neu += abgleichen(bid, u)["neu"]
    return neu


# ------------------------------------------------------------------ Ereignisse für Kalender und Dashboard

def _abholzeit(wert):
    m = None if str(wert or "").strip().lower() == kb.ZEIT_GENERELL.lower() else kb.zeit_minuten(wert)          # dieselbe Lesart wie auf der Startseite
    return kb.zeit_text(m) if m is not None else kb.ZEIT_GENERELL


def _zeit(wert):
    m = re.search(r"(\d{1,2}):(\d{2})", str(wert or ""))
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else ""


def ereignisse(von, bis, f=None, standort=None):
    """Alle Termine im Zeitraum, aus den bestehenden Modulen gelesen (keine eigene Kalenderdatenhaltung):
    Produktionsaufgaben, Kundenabholungen, Mietgeräterückgaben (und später Abwesenheiten)."""
    f = f or {}
    von, bis = term.als_tag(von), term.als_tag(bis)
    u, h = uid(), heute()
    ev = []
    namen = {str(standort[0]).lower(), str(standort[1]).lower()} if standort else None
    con = _con()
    try:
        typ = f.get("typ") or ""
        if typ in ("", "herstellung", "dekoration"):
            for t in con.execute("SELECT * FROM prod_aufgaben WHERE unternehmen_id=? AND faellig>=? AND faellig<=? AND status!='storniert'", (u, von.isoformat(), bis.isoformat())).fetchall():
                if typ and t["typ"] != typ:
                    continue
                d = _fertig_machen(t, h)
                dd = d["details"]
                if d["manuell"]:
                    untertitel = " · ".join(x for x in (dd.get("kunde"), dd.get("produkt")) if x) or "manuelle Aufgabe"
                else:
                    untertitel = f"{dd.get('kunde', '')} · {dd.get('bestellnummer', '')}"
                ev.append({"datum": t["faellig"], "zeit": "", "typ": t["typ"], "art": t["art"], "arten": [t["art"]], "titel": f"{d['typ_name']} {d['art_name']}" if not d["manuell"] else d["art_name"],
                           "untertitel": untertitel, "standort": t["standort"] or "", "status": t["status"], "status_name": d["status_name"],
                           "link": f"/admin/produktion/aufgabe?id={t['id']}", "ueberfaellig": d["ueberfaellig"], "kennzeichen": (["manuell verschoben"] if t["manuell_verschoben"] else [])})
        if typ in ("", "abholung", "rueckgabe"):
            for b in con.execute("SELECT * FROM kb_bestellungen WHERE unternehmen_id=? AND storniert=0 AND " + kb.an_tag("BETWEEN ? AND ?"), (u, *[von.isoformat(), bis.isoformat()] * 2)).fetchall() if typ in ("", "abholung") else []:
              posten = _posten_laden(con, b["id"])
              tage = kb.abholtage(b, posten)
              for tag in [t for t in tage if von.isoformat() <= t <= bis.isoformat()]:            # je Abholtag ein Eintrag mit den Arten dieses Tages
                arten = {(erkenne_art(p, b["quelle"])[0]) for p in posten if _tag(p, b) == tag} - {None}
                art = (sorted(arten)[0] if len(arten) == 1 else "gemischt") if arten else "sonstiges"
                ev.append({"datum": tag, "zeit": _abholzeit(b["abholzeit"]), "typ": "abholung", "art": art, "arten": sorted(a for a in arten if a in PLAN_ARTEN) or [art],
                           "titel": "Kundenabholung",
                           "untertitel": f"{b['kunde_name'] or ''} · {b['bestellnummer']}", "standort": b["standort"] or "",
                           "status": "abgeholt" if b["abholstatus"] == "abgeholt" else "offen", "status_name": "abgeholt" if b["abholstatus"] == "abgeholt" else "offen",
                           "link": f"/admin/auftrag?id={b['id']}", "auftrag_id": b["id"], "ueberfaellig": False, "kennzeichen": ["mehrere Abholtage"] if len(tage) > 1 else []})
            if typ in ("", "rueckgabe"):
                gesehen = set()
                if con.execute("SELECT name FROM sqlite_master WHERE name='shop_reservierungen'").fetchone():
                    for r in con.execute("SELECT g.name, g.groesse, r.ende, b.bestellnummer FROM shop_reservierungen r JOIN shop_geraete g ON g.id=r.geraet_id JOIN shop_bestellungen b ON b.id=r.bestellung_id "
                                         "WHERE r.unternehmen_id=? AND r.status='reserviert' AND substr(r.ende,1,10)>=? AND substr(r.ende,1,10)<=?", (u, von.isoformat(), bis.isoformat())).fetchall():
                        k = con.execute("SELECT id, kunde_name, standort, storniert FROM kb_bestellungen WHERE bestellnummer=? AND unternehmen_id=?", (r["bestellnummer"], u)).fetchone()
                        if not k or k["storniert"]:
                            continue
                        gesehen.add(r["bestellnummer"])
                        zr = _rueckgabe_stand(con, u, r["bestellnummer"], r["name"])
                        ev.append({"datum": r["ende"][:10], "zeit": _zeit(r["ende"]), "typ": "rueckgabe", "art": term.ART_VITRINE, "arten": [term.ART_VITRINE], "titel": f"Rückgabe {r['name']}",
                                   "untertitel": f"{k['kunde_name'] or ''} · {r['bestellnummer']}" + (f" · zurück {zr['zurueck_am'][:16].replace('T', ' ')}" if zr else ""),
                                   "standort": k["standort"] or "", "status": "zurueck" if zr else "offen", "status_name": "zurückgegeben" if zr else "offen",
                                   "bestellnummer": r["bestellnummer"], "geraet": r["name"], "soll": r["ende"],
                                   "link": f"/admin/auftrag?id={k['id']}", "auftrag_id": k["id"], "ueberfaellig": (not zr) and r["ende"][:10] < h.isoformat(), "kennzeichen": []})
                for b in con.execute("SELECT * FROM kb_bestellungen WHERE unternehmen_id=? AND storniert=0 AND rueckgabe IS NOT NULL AND rueckgabe!='' AND substr(rueckgabe,1,10)>=? AND substr(rueckgabe,1,10)<=?",
                                     (u, von.isoformat(), bis.isoformat())).fetchall():
                    if b["bestellnummer"] in gesehen:
                        continue
                    zr = _rueckgabe_stand(con, u, b["bestellnummer"], "")
                    ev.append({"datum": b["rueckgabe"][:10], "zeit": _zeit(b["rueckgabe"]), "typ": "rueckgabe", "art": b["produktart"] if b["produktart"] in PLAN_ARTEN else term.ART_VITRINE,
                               "arten": [b["produktart"] if b["produktart"] in PLAN_ARTEN else term.ART_VITRINE],
                               "titel": "Rückgabe Mietgerät", "untertitel": f"{b['kunde_name'] or ''} · {b['bestellnummer']}" + (f" · zurück {zr['zurueck_am'][:16].replace('T', ' ')}" if zr else ""),
                               "standort": b["standort"] or "", "status": "zurueck" if zr else "offen", "bestellnummer": b["bestellnummer"], "geraet": "", "soll": b["rueckgabe"],
                               "status_name": "zurückgegeben" if zr else "offen", "link": f"/admin/auftrag?id={b['id']}", "auftrag_id": b["id"],
                               "ueberfaellig": (not zr) and b["rueckgabe"][:10] < h.isoformat(), "kennzeichen": []})
    finally:
        con.close()
    if typ in ("", "abwesenheit"):
        for quelle in ABWESENHEITS_QUELLEN:
            try:
                ev += list(quelle(von, bis, u, f))
            except Exception as exc:
                print("Kalender: Abwesenheitsquelle:", exc, flush=True)
    if f.get("art"):
        ev = [e for e in ev if f["art"] in (e.get("arten") or [e["art"]])]     # gemischte Aufträge erscheinen unter jeder ihrer Produktarten
    if f.get("standort"):
        ev = [e for e in ev if (e["standort"] or "").lower() == f["standort"].lower()
              or e["typ"] == "abwesenheit" and (not e.get("standorte") or f["standort"].lower() in {str(s).lower() for s in e["standorte"]})]
    if namen:
        ev = [e for e in ev if (e["standort"] or "").lower() in namen]
    if f.get("status"):
        ev = [e for e in ev if e["status"] == f["status"] or (f["status"] == "ueberfaellig" and e.get("ueberfaellig"))]
    ev.sort(key=lambda e: (e["datum"], "12:00" if e["zeit"] == kb.ZEIT_GENERELL else e["zeit"] or "00:00", e["typ"], e["titel"]))
    return ev


def kennzahlen():
    """Zahlen für das Dashboard – ausschließlich tatsächliche Daten."""
    u, h = uid(), heute()
    con = _con()
    try:
        def eins(sql, *a):
            return con.execute(sql, (u,) + a).fetchone()[0] or 0
        k = {
            "heute": eins("SELECT COUNT(*) FROM prod_aufgaben WHERE unternehmen_id=? AND status IN ('offen','in_arbeit') AND typ='herstellung' AND faellig=?", h.isoformat()),
            "offen": eins("SELECT COUNT(*) FROM prod_aufgaben WHERE unternehmen_id=? AND status IN ('offen','in_arbeit')"),
            "ueberfaellig": eins("SELECT COUNT(*) FROM prod_aufgaben WHERE unternehmen_id=? AND status IN ('offen','in_arbeit') AND faellig<?", h.isoformat()),
            "dekoration_heute": eins("SELECT COUNT(*) FROM prod_aufgaben WHERE unternehmen_id=? AND status IN ('offen','in_arbeit') AND typ='dekoration' AND faellig=?", h.isoformat()),
            "abholungen_heute": eins("SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND storniert=0 AND status='offen' AND abholstatus!='abgeholt' AND " + kb.an_tag("=?"), *[h.isoformat()] * 2),
            "abholungen_woche": eins("SELECT COUNT(*) FROM kb_bestellungen WHERE unternehmen_id=? AND storniert=0 AND status='offen' AND abholstatus!='abgeholt' AND " + kb.an_tag("BETWEEN ? AND ?"), *[h.isoformat(), (h + timedelta(days=7)).isoformat()] * 2),
            "fehler": con.execute("SELECT COUNT(*) FROM auf_aktualisierung WHERE unternehmen_id=? AND status='offen' AND letzter_fehler IS NOT NULL", (u,)).fetchone()[0],
        }
    finally:
        con.close()
    k["unklar"] = len(unklare_posten())
    k["rueckgaben_heute"] = len([e for e in ereignisse(h, h, {"typ": "rueckgabe"}) if e["status"] != "zurueck"])
    k["rueckgaben_woche"] = len([e for e in ereignisse(h, h + timedelta(days=7), {"typ": "rueckgabe"}) if e["status"] != "zurueck"])
    k["rueckgaben_ueberfaellig"] = len([e for e in ereignisse(h - timedelta(days=60), h - timedelta(days=1), {"typ": "rueckgabe"}) if e["status"] != "zurueck"])
    return k


def unklare_posten():
    """Posten offener, künftiger Aufträge, deren Produktart nicht erkennbar ist (brauchen eine manuelle Zuordnung)."""
    u, h = uid(), heute()
    con = _con()
    try:
        erg = []
        for b in con.execute("SELECT * FROM kb_bestellungen WHERE unternehmen_id=? AND storniert=0 AND status!='erledigt' AND " + kb.an_tag(">=?") + " ORDER BY abholdatum, id", (u, *[h.isoformat()] * 2)).fetchall():
            for p in _posten_laden(con, b["id"]):
                if erkenne_art(p, b["quelle"])[1] == "unklar":
                    erg.append({"bestell_id": b["id"], "bestellnummer": b["bestellnummer"], "kunde": b["kunde_name"], "abholdatum": _tag(p, b),
                                "posten_id": p["id"], "produkt": p["produkt"]})
        return erg
    finally:
        con.close()


# ------------------------------------------------------------------ Rückgaben von Mietgeräten (tatsächlich erfolgt)

def _rueckgabe_stand(con, u, bestellnummer, geraet):
    """Die gültige (nicht zurückgenommene) Rückgabe-Erfassung eines Auftrags/Geräts oder None."""
    z = con.execute("SELECT * FROM prod_rueckgaben WHERE unternehmen_id=? AND bestellnummer=? AND geraet=? AND storniert_am IS NULL ORDER BY id DESC", (u, bestellnummer, geraet or "")).fetchone()
    if not z and geraet == "":
        z = con.execute("SELECT * FROM prod_rueckgaben WHERE unternehmen_id=? AND bestellnummer=? AND storniert_am IS NULL ORDER BY id DESC", (u, bestellnummer)).fetchone()
    return z


def rueckgaben_liste(bestellnummer):
    """Alle Erfassungen zu einem Auftrag, auch zurückgenommene – damit nachvollziehbar bleibt, was geschah."""
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT * FROM prod_rueckgaben WHERE unternehmen_id=? AND bestellnummer=? ORDER BY id", (uid(), bestellnummer)).fetchall()]
    finally:
        con.close()


def rueckgabe_erfassen(bestellnummer, geraet, soll, wer, pin="", standort=None, notiz=""):
    """Hält fest, dass ein Mietgerät tatsächlich zurück ist. Ändert die Buchung (Reservierung) nicht.
    Nur für Aufträge dieses Unternehmens; doppelte Erfassung wird abgelehnt."""
    u = uid()
    person = _person(pin, standort[0]) if (pin or standort) else None
    con = _con()
    try:
        with dbk.transaktion(con):
            b = con.execute("SELECT id, standort, rueckgabe FROM kb_bestellungen WHERE bestellnummer=? AND unternehmen_id=?", (bestellnummer, u)).fetchone()
            if not b:
                raise Fehler("Diesen Auftrag gibt es nicht.")
            if standort and str(b["standort"] or "").lower() not in {str(standort[0]).lower(), str(standort[1]).lower()}:
                raise Fehler("Dieser Auftrag gehört zu einem anderen Standort.")
            if _rueckgabe_stand(con, u, bestellnummer, geraet or ""):
                raise Fehler("Die Rückgabe ist bereits erfasst.")
            con.execute("INSERT INTO prod_rueckgaben (unternehmen_id, bestellnummer, geraet, soll, zurueck_am, wer, wer_id, standort, notiz) VALUES (?,?,?,?,?,?,?,?,?)",
                        (u, bestellnummer, geraet or "", soll or b["rueckgabe"] or "", jetzt(), person["name"] if person else wer, person["id"] if person else "",
                         standort[1] if standort else "", str(notiz or "")[:300]))
    finally:
        con.close()
    return "Rückgabe erfasst."


def rueckgabe_zuruecknehmen(bestellnummer, geraet, wer):
    """Nimmt eine Erfassung zurück (z. B. versehentlich). Sie bleibt mit Zeit und Person gespeichert."""
    con = _con()
    try:
        with dbk.transaktion(con):
            n = con.execute("UPDATE prod_rueckgaben SET storniert_am=?, storniert_von=? WHERE unternehmen_id=? AND bestellnummer=? AND geraet=? AND storniert_am IS NULL",
                            (jetzt(), wer, uid(), bestellnummer, geraet or "")).rowcount
            if not n:
                raise Fehler("Es gibt keine gültige Erfassung zum Zurücknehmen.")
    finally:
        con.close()
    return "Erfassung zurückgenommen."


# ------------------------------------------------------------------ Manuelle Aufgaben (ersetzen den alten Produktionsplan)

def _alt_standort_name(h):
    return h or ""


def manuell_anlegen(art, faellig, kunde, was, notiz, standort, wer):
    """Eine von Hand angelegte Produktionsaufgabe (kein Kundenauftrag). Nie von der automatischen Planung berührt."""
    if art not in ALT_BEREICHE.values():
        raise Fehler("Bitte einen Bereich wählen.")
    tag = term.als_tag(faellig)
    if not tag:
        raise Fehler("Bitte ein gültiges Datum angeben.")
    kunde, was, notiz = str(kunde or "").strip()[:180], str(was or "").strip()[:500], str(notiz or "").strip()[:500]
    if not (kunde or was):
        raise Fehler("Bitte Name oder bestellten Inhalt angeben.")
    con = _con()
    try:
        with dbk.transaktion(con):
            tid = _manuell_einfuegen(con, uid(), f"neu:{uuid.uuid4().hex[:12]}", art, tag.isoformat(), {"kunde": kunde, "produkt": was, "notiz": notiz, "quelle": "manuell"}, standort, "offen")
            _log(con, tid, "angelegt", wer, bemerkung="Manuell angelegt")
    finally:
        con.close()
    return tid


def _manuell_einfuegen(con, u, schluessel, art, faellig, details, standort, status):
    cur = con.execute("INSERT INTO prod_aufgaben (unternehmen_id, bestellung_id, schluessel, art, typ, faellig, auto_faellig, status, details, standort, erstellt_am, geaendert_am) "
                      "VALUES (?,0,?,?,'herstellung',?,?,?,?,?,?,?)", (u, schluessel, art, faellig, faellig, status, json.dumps(details, ensure_ascii=False), standort or "", jetzt(), jetzt()))
    return cur.lastrowid


def manuell_aendern(aufgabe_id, art, faellig, kunde, was, notiz, standort, wer):
    t = aufgabe(aufgabe_id)
    if not t or not t["manuell"]:
        raise Fehler("Nur manuell angelegte Aufgaben lassen sich so bearbeiten.")
    if t["status"] in ("fertig", "storniert"):
        raise Fehler("Eine abgeschlossene Aufgabe wird nicht mehr geändert. Bitte erst wieder öffnen.")
    tag = term.als_tag(faellig)
    if art not in ALT_BEREICHE.values() or not tag:
        raise Fehler("Bereich oder Datum fehlt.")
    neu = dict(t["details"], kunde=str(kunde or "").strip()[:180], produkt=str(was or "").strip()[:500], notiz=str(notiz or "").strip()[:500])
    if not (neu["kunde"] or neu["produkt"]):
        raise Fehler("Bitte Name oder bestellten Inhalt angeben.")
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE prod_aufgaben SET art=?, faellig=?, auto_faellig=?, details=?, standort=?, geaendert_am=? WHERE id=? AND unternehmen_id=? AND bestellung_id=0",
                        (art, tag.isoformat(), tag.isoformat(), json.dumps(neu, ensure_ascii=False), standort or "", jetzt(), aufgabe_id, uid()))
            _log(con, aufgabe_id, "bearbeitet", wer, vorher={"art": t["art"], "faellig": t["faellig"], "details": t["details"], "standort": t["standort"]},
                 nachher={"art": art, "faellig": tag.isoformat(), "details": neu, "standort": standort or ""})
    finally:
        con.close()
    return "Gespeichert."


# ------------------------------------------------------------------ Übernahme des alten Produktionsplans

def _alt_zeit(text):
    try:
        return datetime.strptime(str(text or ""), "%d.%m.%Y %H:%M").strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def alt_liste():
    """Alle Aufträge des alten Produktionsplans (nur lesen) mit Zustand und Stand der Übernahme."""
    quelle = H.get("alt_jobs")
    alt = list(quelle()) if quelle else []
    u = uid()
    con = _con()
    try:
        verkn = {r["alt_id"]: r for r in con.execute("SELECT * FROM prod_alt_verknuepfung WHERE unternehmen_id=?", (u,)).fetchall()}
        erg = []
        for a in alt:
            j = a["job"]
            v = verkn.get(j["id"])
            zust = {"open": "offen", "started": "in_arbeit", "done": "fertig"}.get(a.get("state") or "open", "offen")
            if not j.get("active", True):
                zust = "storniert"
            erg.append({"alt_id": j["id"], "standort_id": a["standort_id"], "standort": a["standort"], "bereich": j["section"], "art": ALT_BEREICHE.get(j["section"]),
                        "kunde": j.get("customer_name", ""), "was": j.get("order_text", ""), "titel": j.get("title", ""), "faellig": j["due_date"], "notiz": j.get("note", ""),
                        "bild": j.get("image_filename", ""), "quelle": j.get("source", ""), "status": zust, "erledigt_von": a.get("completed_by", ""),
                        "stand_zeit": a.get("updated_at", ""), "aufgabe_id": v["aufgabe_id"] if v else None, "uebernommen_am": v["am"] if v else None})
        return erg
    finally:
        con.close()


def alt_vorschau():
    """Zeigt, was eine Übernahme tun würde. Schreibt nichts."""
    liste = alt_liste()
    h = heute()
    offen = [x for x in liste if not x["aufgabe_id"]]
    for x in offen:
        d = term.als_tag(x["faellig"])
        x["hinweise"] = ([f"Termin liegt in der Vergangenheit und die Aufgabe ist noch {('in Arbeit' if x['status'] == 'in_arbeit' else 'offen')}"] if d and d < h and x["status"] in ("offen", "in_arbeit") else []) \
            + (["im alten Plan bereits abgeschaltet – wird als storniert übernommen"] if x["status"] == "storniert" else []) \
            + (["mit Foto (das Foto bleibt am bisherigen Ort)"] if x["bild"] else [])
    return {"offen": offen, "uebernommen": [x for x in liste if x["aufgabe_id"]], "gesamt": len(liste),
            "laufend": alt_laufend()}


def alt_uebernehmen(alt_ids, wer):
    """Übernimmt die gewählten Aufträge des alten Plans (wiederholbar, keine Doppelungen). Der alte Bestand bleibt unverändert liegen.
    -> (neu, schon_vorhanden)"""
    u = uid()
    liste = {x["alt_id"]: x for x in alt_liste()}
    neu = schon = 0
    for aid in alt_ids:
        x = liste.get(str(aid))
        if not x or not x["art"]:
            continue
        con = _con()
        try:
            with dbk.transaktion(con):
                if con.execute("SELECT 1 FROM prod_alt_verknuepfung WHERE unternehmen_id=? AND alt_id=?", (u, x["alt_id"])).fetchone():
                    schon += 1
                    continue
                d = {"kunde": x["kunde"], "produkt": x["was"], "notiz": x["notiz"], "quelle": "alt", "alt_id": x["alt_id"], "alt_bereich": x["bereich"],
                     "alt_standort": x["standort"], "alt_quelle": x["quelle"], "bild": x["bild"]}
                tid = _manuell_einfuegen(con, u, f"alt:{x['alt_id']}", x["art"], x["faellig"], d, x["standort"], x["status"])
                if x["status"] == "fertig":
                    con.execute("UPDATE prod_aufgaben SET erledigt_am=?, erledigt_von=?, erledigt_standort=? WHERE id=?",
                                (_alt_zeit(x["stand_zeit"]) or jetzt(), x["erledigt_von"] or "(aus dem alten Plan, ohne Namen)", x["standort"], tid))
                con.execute("INSERT INTO prod_alt_verknuepfung (unternehmen_id, alt_id, alt_standort, aufgabe_id, am, wer, alt_stand) VALUES (?,?,?,?,?,?,?)",
                            (u, x["alt_id"], x["standort_id"], tid, jetzt(), wer, json.dumps({k: x[k] for k in ("status", "erledigt_von", "stand_zeit", "faellig", "bereich")}, ensure_ascii=False)))
                _log(con, tid, "uebernommen", wer, bemerkung="Aus dem alten Produktionsplan übernommen" + (f"; erledigt von {x['erledigt_von']} am {x['stand_zeit']}" if x["status"] == "fertig" else ""),
                     nachher={"status": x["status"], "faellig": x["faellig"], "bereich": x["bereich"]})
                neu += 1
        finally:
            con.close()
    return neu, schon


def alt_laufend():
    con = _con()
    try:
        z = con.execute("SELECT wert FROM prod_meta WHERE unternehmen_id=? AND schluessel='alt_laufend'", (uid(),)).fetchone()
        return bool(z and z["wert"] == "1")
    finally:
        con.close()


def alt_laufend_setzen(an):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("INSERT INTO prod_meta (unternehmen_id, schluessel, wert) VALUES (?, 'alt_laufend', ?) ON CONFLICT(unternehmen_id, schluessel) DO UPDATE SET wert=excluded.wert",
                        (uid(), "1" if an else "0"))
    finally:
        con.close()


def alt_nachziehen(wer="System"):
    """Neue Einträge im alten Plan (z. B. über die Schnittstelle) in die neue Übersicht holen – nur wenn die Übernahme als laufend eingeschaltet ist."""
    if not alt_laufend():
        return 0
    return alt_uebernehmen([x["alt_id"] for x in alt_liste() if not x["aufgabe_id"]], wer)[0]


def alt_verknuepfte_ids():
    """IDs der Altaufträge, die bereits in der neuen Übersicht geführt werden (der alte Plan blendet sie aus)."""
    try:
        con = _con()
        try:
            return {r["alt_id"] for r in con.execute("SELECT alt_id FROM prod_alt_verknuepfung WHERE unternehmen_id=?", (uid(),)).fetchall()}
        finally:
            con.close()
    except Exception:
        return set()


# ------------------------------------------------------------------ Eingeschränkte Ansicht für die Produktion

def produktionsansicht(bestell_id):
    """Alles, was zum Herstellen und Bereitstellen gebraucht wird – ohne Preise, Zahlung, Kontaktdaten und Kundennamen.
    Gedacht für Benutzer ohne Recht auf die Kundenaufträge. -> dict oder None"""
    u, h = uid(), heute()
    con = _con()
    try:
        b = con.execute("SELECT * FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bestell_id, u)).fetchone()
        if not b:
            return None
        posten = []
        for p in _posten_laden(con, b["id"]):
            art, sicher = erkenne_art(p, b["quelle"])
            posten.append({"produkt": p["produkt"], "menge": p["menge"], "abholdatum": p["abholdatum"] or "", "art": art, "art_name": ART_MANUELL_NAMEN.get(art) or term.ART_NAMEN.get(art, "") if art else "",
                           "gruppen": [(g, w) for g, w in _gruppen(p["variante"]) if _ohne_preise(w)], "sonderwunsch": _ohne_preise(p["hinweis"])})
        aufgaben = [{k: t[k] for k in ("id", "faellig", "status", "status_name", "typ", "typ_name", "art", "art_name", "ueberfaellig")}      # bewusst ohne Details (enthalten den Kundennamen)
                    for t in (_fertig_machen(z, h) for z in con.execute("SELECT * FROM prod_aufgaben WHERE unternehmen_id=? AND bestellung_id=? ORDER BY faellig, id", (u, b["id"])).fetchall())]
        geraete = _geraete(con, u, b["bestellnummer"])
        zr = _rueckgabe_stand(con, u, b["bestellnummer"], "")
        return {"id": b["id"], "bestellnummer": b["bestellnummer"], "abholdatum": b["abholdatum"] or "", "abholzeit": b["abholzeit"] or "", "standort": b["standort"] or "",
                "notiz": _ohne_preise(b["kundennotiz"]), "rueckgabe": b["rueckgabe"] or "", "storniert": bool(b["storniert"]), "posten": posten, "aufgaben": aufgaben,
                "geraete": geraete, "rueckgabe_erfasst": dict(zr) if zr else None}
    finally:
        con.close()


def rueckgaben_verlauf(limit=60):
    """Die zuletzt erfassten Rückgaben (auch zurückgenommene) – für die Nachvollziehbarkeit."""
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT * FROM prod_rueckgaben WHERE unternehmen_id=? ORDER BY id DESC LIMIT ?", (uid(), limit)).fetchall()]
    finally:
        con.close()
