#!/usr/bin/env python3
"""AP07 – Kunden- und Auftragsverwaltung: die Logik (ohne Seiten).

Es gibt KEINE zweite Auftragsverwaltung: der verbindliche Auftrag bleibt ``kb_bestellungen`` (Modul
``kundenbestellungen``). Dieses Modul ergänzt ihn additiv um

* Standort, Rückgabe, Produktart, Herkunft, Stornierung und Schutz vor Überschreiben,
* Abholung / Zahlung / Rechnungswunsch mit persönlicher PIN (Kennung aus ``mitarbeiter.py``),
* Änderungswünsche der Standorte mit Genehmigung und lückenlosem Verlauf,
* offene Aufgaben für die Verwaltung (Dashboard).

Alle Schreibvorgänge laufen in ``datenbank.transaktion``. Das Änderungsprotokoll (``sicherheit.protokollieren``)
wird nie innerhalb einer offenen Transaktion geschrieben.
Standorte sehen nur Aufträge ihres Standorts und nie Einkaufspreise (hier kommen keine vor).
"""
import json
import re
import uuid
from datetime import date, datetime, timedelta

import datenbank as dbk
import suchhilfe
from zoneinfo import ZoneInfo

DB_PFAD = None
KB = None
H = {}
BERLIN = ZoneInfo("Europe/Berlin")

# Felder, die ein Standort als „strukturierte Änderung“ vorschlagen darf
AENDERBARE_FELDER = [
    ("abholdatum", "Abholdatum"),
    ("abholzeit", "Abholzeit"),
    ("kunde_name", "Name der Kundschaft"),
    ("kunde_telefon", "Telefon"),
    ("kunde_email", "E-Mail"),
    ("kundennotiz", "Sonderwunsch / Hinweis"),
]
AENDERBARE_NAMEN = dict(AENDERBARE_FELDER)

HERKUENFTE = [("wordpress", "WordPress-Seite"), ("neuer_shop", "Neuer Shop"), ("vitrine", "Vitrine"),
              ("tonne", "Eistonne"), ("manuell", "Manuell erfasst")]
PRODUKTARTEN = [("torte", "Torte"), ("praline", "Eispralinen"), ("vitrine", "Vitrine (Miete)"),
                ("tonne", "Eistonne"), ("sonstiges", "Sonstiges")]
AUFGABEN_ARTEN = {
    "neue_bestellung": "Neuer Kundenauftrag",
    "aenderung": "Änderungswunsch von einem Standort",
    "rechnung": "Rechnung erstellen",
    "mail_unklar": "E-Mail ohne sichere Zuordnung",
    "uebergabe": "Shop-Bestellung nicht übergeben",
    "nacharbeit": "Gerätebuchung muss nachgearbeitet werden",
    "wunsch_haengt": "Änderungswunsch hängt in Bearbeitung",
    "mailversand": "E-Mail-Versand braucht Aufmerksamkeit",
    "abgleich_fehler": "Produktionsaktualisierung fehlgeschlagen",
}
SPERRE_SEKUNDEN = 120

# Schnittstelle für AP08 (automatische Produktionsaufträge): Funktionen, die nach jeder GENEHMIGTEN Änderung
# mit {"bestell_id", "bestellnummer", "vorher", "nachher", "wer"} aufgerufen werden.
AENDERUNGS_HAKEN = []      # Nur zusätzlicher Hinweis, NICHT zuverlässig. Verbindlich ist die Warteschlange ``auf_aktualisierung`` (siehe unten).
AKTUALISIERER = []         # Funktionen (bestell_id, unternehmen_id), die Folgearbeiten eines Auftrags abgleichen; müssen wiederholbar sein.


class Fehler(Exception):
    pass


def jetzt():
    return datetime.now(BERLIN).replace(tzinfo=None)


def zeitstempel():
    return jetzt().strftime("%Y-%m-%d %H:%M:%S")


def heute():
    return jetzt().date().isoformat()


def uid():
    try:
        return int(H["unternehmen"]())
    except Exception:
        return 1


def _con():
    return dbk.verbinden(DB_PFAD)


def init(db_pfad, kb_modul, helfer=None):
    global DB_PFAD, KB
    DB_PFAD, KB = db_pfad, kb_modul
    H.update(helfer or {})
    con = _con()
    try:
        with dbk.transaktion(con):
            struktur(con)
    finally:
        con.close()
    KB.UNTERNEHMEN = uid
    KB.NACH_COMMIT = lambda bid: _nachlauf(bid)
    KB.NACH_LOESCHEN = lambda c, bid: aktualisierung_anfordern(c, bid, 'geloescht', uid())
    KB.SCHUTZ_PRUEFEN = _schutz
    KB.NACH_SPEICHERN = _nach_speichern
    KB.WEBSEITENSTATUS = _webseitenstatus


def struktur(con):
    """Additiv und beliebig oft ausführbar."""
    neue = [
        ("standort", "TEXT"), ("rueckgabe", "TEXT"), ("unternehmen_id", "INTEGER NOT NULL DEFAULT 1"),
        ("produktart", "TEXT"), ("abholstatus", "TEXT NOT NULL DEFAULT 'offen'"), ("abgeholt_am", "TEXT"),
        ("abgeholt_von_id", "TEXT"), ("abgeholt_von", "TEXT"), ("abgeholt_standort", "TEXT"),
        ("zahl_bestaetigt", "TEXT NOT NULL DEFAULT 'offen'"), ("zahl_am", "TEXT"), ("zahl_von_id", "TEXT"),
        ("rechnung_noetig", "INTEGER NOT NULL DEFAULT 0"), ("rechnung_erledigt_am", "TEXT"),
        ("produktionsstatus", "TEXT NOT NULL DEFAULT 'offen'"), ("storniert", "INTEGER NOT NULL DEFAULT 0"),
        ("sync_geschuetzt", "INTEGER NOT NULL DEFAULT 0"), ("sperre_bis", "TEXT"),
    ]
    for name, definition in neue:
        dbk.spalte_ergaenzen(con, "kb_bestellungen", name, definition)
    dbk.spalte_ergaenzen(con, "kb_posten", "produktart", "TEXT")
    for name in POSTEN_NUMMERN:
        dbk.spalte_ergaenzen(con, "kb_posten", name, "INTEGER")
    dbk.spalte_ergaenzen(con, "kb_geloescht", "unternehmen_id", "INTEGER NOT NULL DEFAULT 1")
    con.execute("""CREATE TABLE IF NOT EXISTS kb_verlauf (
        id INTEGER PRIMARY KEY AUTOINCREMENT, bestellung_id INTEGER NOT NULL, zeit TEXT NOT NULL,
        art TEXT NOT NULL, wer_id TEXT, wer TEXT, standort TEXT, vorher TEXT, nachher TEXT, bemerkung TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS kb_verlauf_best ON kb_verlauf(bestellung_id)")
    con.execute("""CREATE TABLE IF NOT EXISTS kb_aenderungswuensche (
        id INTEGER PRIMARY KEY AUTOINCREMENT, bestellung_id INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'offen',
        original TEXT NOT NULL, wunsch_text TEXT, wunsch TEXT, mitarbeiter_id TEXT, mitarbeiter TEXT, standort TEXT,
        erfasst_am TEXT NOT NULL, bemerkung TEXT, entschieden_am TEXT, entschieden_von TEXT, kommentar TEXT, angewendet TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS kb_wuensche_status ON kb_aenderungswuensche(status)")
    con.execute("""CREATE TABLE IF NOT EXISTS auf_aufgaben (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, art TEXT NOT NULL,
        bezug_id INTEGER NOT NULL, titel TEXT, erstellt_am TEXT NOT NULL, erledigt_am TEXT, erledigt_von TEXT,
        UNIQUE(art, bezug_id))""")
    con.execute("CREATE INDEX IF NOT EXISTS auf_aufgaben_offen ON auf_aufgaben(erledigt_am)")
    # „Neu eingegangen“: ein neuer Auftrag bleibt neu, bis er gedruckt oder abgelegt ist. Hinweise, die nach der früheren
    # 7-Tage-Regel schon verfallen waren, werden bei der Umstellung einmalig geschlossen – sonst stünde der ganze Altbestand als neu da.
    if "angesehen_am" not in dbk.spalten(con, "auf_aufgaben"):
        con.execute("UPDATE auf_aufgaben SET erledigt_am=?, erledigt_von='Umstellung' WHERE art='neue_bestellung' AND erledigt_am IS NULL AND erstellt_am<?",
                    (zeitstempel(), (jetzt() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")))
    dbk.spalte_ergaenzen(con, "auf_aufgaben", "angesehen_von", "TEXT")
    dbk.spalte_ergaenzen(con, "auf_aufgaben", "angesehen_am", "TEXT")
    # Gerätebuchungen, die nach einem Teilfehler nachgearbeitet werden müssen (dauerhaft, sichtbar, wiederholbar)
    con.execute("""CREATE TABLE IF NOT EXISTS auf_nacharbeit (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, art TEXT NOT NULL, bestell_id INTEGER,
        bestellnummer TEXT NOT NULL, daten TEXT, versuche INTEGER NOT NULL DEFAULT 0, letzter_fehler TEXT, erstellt_am TEXT NOT NULL,
        naechster_versuch TEXT, erledigt_am TEXT)""")
    # Dauerhafte Warteschlange: Aufträge, deren Folgearbeiten (zum Beispiel Produktionsaufgaben) noch zu aktualisieren sind
    con.execute("""CREATE TABLE IF NOT EXISTS auf_aktualisierung (
        bestell_id INTEGER PRIMARY KEY, unternehmen_id INTEGER NOT NULL DEFAULT 1, grund TEXT, version INTEGER NOT NULL DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'offen', versuche INTEGER NOT NULL DEFAULT 0, letzter_fehler TEXT,
        angefordert_am TEXT NOT NULL, naechster_versuch TEXT, erledigt_am TEXT)""")


# ------------------------------------------------------------------ Hilfen

def herkunft_von(zeile):
    nr = (zeile.get("bestellnummer") or "")
    quelle = zeile.get("quelle") or ""
    if quelle == "manuell":
        return "manuell"
    if quelle == "reservierung":
        return "neuer_shop" if nr.startswith("OPS-") else "vitrine"
    if quelle == "eistonne":
        return "tonne"
    return "neuer_shop" if nr.startswith("OPS-") else "wordpress"


def herkunft_name(zeile):
    return dict(HERKUENFTE).get(herkunft_von(zeile), "")


def art_raten(posten, quelle):
    """Produktart eines Auftrags aus den Posten oder der Quelle."""
    if quelle == "reservierung":
        return "vitrine"
    if quelle == "eistonne":
        return "tonne"
    arten = {(p.get("produktart") or "").strip() for p in (posten or []) if (p.get("produktart") or "").strip()}
    if len(arten) == 1:
        return arten.pop()
    if len(arten) > 1:
        return "gemischt"
    text = " ".join((p.get("produkt") or "").lower() for p in (posten or []))
    for schluessel, wort in (("torte", "torte"), ("praline", "praline"), ("tonne", "tonne"), ("vitrine", "vitrine")):
        if wort in text:
            return schluessel
    return "sonstiges"


def standort_passt(zeile, standort_id, standort_name=""):
    """Gehört der Auftrag zu diesem Standort? Ohne hinterlegten Standort: nein (nur die Verwaltung sieht ihn)."""
    s = (zeile.get("standort") or "").strip().lower()
    if not s:
        return False
    return s in {str(standort_id or "").strip().lower(), str(standort_name or "").strip().lower()} - {""}


def _standort_ids(name_oder_id):
    """Wandelt einen Standortnamen in die Kennung (wenn bekannt) – damit Namen und Kennungen gleich behandelt werden."""
    try:
        for l in H["get_locations"]():
            if name_oder_id and name_oder_id.strip().lower() in {str(l.get("id", "")).lower(), str(l.get("name", "")).lower()}:
                return l.get("id") or name_oder_id, l.get("name") or name_oder_id
    except Exception:
        pass
    return name_oder_id, name_oder_id


# ------------------------------------------------------------------ Haken im Kundenauftrag

def _schutz(cur, bestell_id):
    z = cur.execute("SELECT sync_geschuetzt FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()
    return bool(z and z["sync_geschuetzt"])


WEBSEITE = "Webseite"            # Name im Verlauf für Stornierungen und Reaktivierungen, die von opapeters.de kommen
WEBSEITE_STORNO = ("cancelled", "storniert", "refunded", "failed", "trash")


def _webseitenstatus(cur, bestell_id, daten, neu=False):
    """Übernimmt eine Stornierung (oder ihre Rücknahme) aus WordPress in den Auftrag, auch wenn er sonst geschützt ist.

    Vorrang hat die Verwaltung: Abgeholte und erledigte Aufträge bleiben, wie sie sind, eine hier zurückgenommene Stornierung wird
    nicht erneut gesetzt, und eine hier vorgenommene Stornierung hebt die Webseite nicht auf. -> True, wenn sich etwas geändert hat."""
    stand = str(daten.get("bestellstatus") or "").strip().lower()
    stand = stand[3:] if stand.startswith("wc-") else stand
    if not stand:
        return False
    z = cur.execute("SELECT storniert, status, abholstatus, abholdatum, unternehmen_id FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()
    letzter = cur.execute("SELECT art, wer FROM kb_verlauf WHERE bestellung_id=? AND art IN ('storniert','wiederhergestellt') ORDER BY id DESC LIMIT 1",
                          (bestell_id,)).fetchone()
    if stand in WEBSEITE_STORNO:
        if z["storniert"] or z["abholstatus"] == "abgeholt" or (z["status"] == "erledigt" and not neu):
            return False
        if letzter and letzter["art"] == "wiederhergestellt" and letzter["wer"] != WEBSEITE:
            return False
        letzter_tag = cur.execute(f"SELECT {KB.LETZTER_TAG} FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()[0]
        if stand == "trash" and letzter_tag and letzter_tag < date.today().isoformat():
            return False             # nach dem Termin aufgeräumt, nicht storniert
        cur.execute("UPDATE kb_bestellungen SET storniert=1, geaendert_am=? WHERE id=?", (zeitstempel(), bestell_id))
        art = "storniert"
    else:
        if not z["storniert"] or not letzter or letzter["art"] != "storniert" or letzter["wer"] != WEBSEITE:
            return False
        cur.execute("UPDATE kb_bestellungen SET storniert=0, status='offen', geaendert_am=? WHERE id=?", (zeitstempel(), bestell_id))
        art = "wiederhergestellt"
    verlauf_schreiben(bestell_id, art, WEBSEITE, bemerkung=f"Von der Webseite übernommen (Status dort: {stand[:40]})", con=cur)
    aktualisierung_anfordern(cur, bestell_id, art, z["unternehmen_id"])
    return True


POSTEN_NUMMERN = ("shop_produkt_id", "wp_produkt_id", "wp_variante_id", "stueck_je")


def _tag_oder_leer(wert):
    """'JJJJ-MM-TT', wenn es diesen Tag gibt, sonst leer."""
    try:
        return date.fromisoformat(wert).isoformat() if isinstance(wert, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", wert) else ""
    except ValueError:
        return ""


def _arten_nach_nummer(cur, posten, unternehmen):
    """Posten der Webseite ohne Produktart: die Art des verknüpften Produkts, damit z. B. „Baklava“ als Torte in die Produktion kommt.
    Eine mitgeschickte Art bleibt. Ohne passende Nummer bleibt der Posten, wie er ist."""
    def nummer(p, feld):
        return int(p[feld]) if str(p.get(feld) or "").isdigit() else 0
    if not any(isinstance(p, dict) and not p.get("produktart") and (nummer(p, "shop_produkt_id") or nummer(p, "wp_produkt_id")) for p in posten) \
            or not dbk.hat_tabelle(cur, "shop_produkte") or "wp_id" not in dbk.spalten(cur, "shop_produkte"):
        return posten
    arten = {}
    for z in cur.execute("SELECT id, wp_id, art FROM shop_produkte WHERE unternehmen_id=?", (unternehmen,)).fetchall():
        arten[("shop_produkt_id", z["id"])] = z["art"]
        if z["wp_id"]:
            arten[("wp_produkt_id", z["wp_id"])] = z["art"]
    ergebnis = []
    for p in posten:
        if isinstance(p, dict) and not p.get("produktart"):
            art = arten.get(("shop_produkt_id", nummer(p, "shop_produkt_id"))) or arten.get(("wp_produkt_id", nummer(p, "wp_produkt_id")))
            p = {**p, "produktart": art} if art else p
        ergebnis.append(p)
    return ergebnis


def abholort_fest():
    """Der feste Abholort, sofern es diesen Standort im Unternehmen gibt, sonst leer."""
    ort = _standort_ids(KB.ABHOLORT)[1]
    return ort if any(l.get("name") == ort for l in (H["get_locations"]() if H.get("get_locations") else [])) else ""


def _abholort_neu(daten, quelle):
    """Abholort eines neuen Auftrags: immer der feste. Nur beim Erfassen in der Verwaltung zählt die Auswahl dort."""
    angabe = _standort_ids(str(daten.get("standort") or "").strip())[1]
    fest = abholort_fest()
    return (angabe or fest) if quelle == "manuell" else (fest or angabe)


def _nach_speichern(cur, bestell_id, daten, neu):
    posten = daten.get("posten") or []
    quelle = (daten.get("quelle") or "webshop")
    if quelle == "webshop":
        posten = _arten_nach_nummer(cur, posten, int(daten.get("unternehmen_id") or uid()))
    art = art_raten([p for p in posten if isinstance(p, dict)], quelle)
    if neu:
        sname = _abholort_neu(daten, quelle)
    else:                # vorhandener Auftrag: Abholort bleibt, wie er ist – ändern kann ihn nur die Verwaltung
        sname = cur.execute("SELECT standort FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()["standort"]
    cur.execute("UPDATE kb_bestellungen SET standort=?, rueckgabe=?, unternehmen_id=?, produktart=? WHERE id=?",
                (sname or "", str(daten.get("rueckgabe") or ""), int(daten.get("unternehmen_id") or uid()), art, bestell_id))
    auftragstag = cur.execute("SELECT abholdatum FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()["abholdatum"] or ""
    for p, z in zip([p for p in posten if isinstance(p, dict)],
                    cur.execute("SELECT id FROM kb_posten WHERE bestellung_id=? ORDER BY id", (bestell_id,)).fetchall()):
        if p.get("produktart"):
            cur.execute("UPDATE kb_posten SET produktart=? WHERE id=?", (str(p["produktart"]), z["id"]))
        for feld in POSTEN_NUMMERN:              # stabile Produktnummern für die Tagesmengen; ohne Angabe bleibt das Feld leer
            if str(p.get(feld) or "").isdigit():
                cur.execute(f"UPDATE kb_posten SET {feld}=? WHERE id=?", (int(p[feld]), z["id"]))
        tag = _tag_oder_leer(p.get("abholdatum"))            # nur ein abweichender Tag; sonst folgt der Artikel dem Auftrag
        if tag and tag != auftragstag:
            cur.execute("UPDATE kb_posten SET abholdatum=? WHERE id=?", (tag, z["id"]))
    aktualisierung_anfordern(cur, bestell_id, "neu" if neu else "import", int(daten.get("unternehmen_id") or uid()))
    _webseitenstatus(cur, bestell_id, daten, neu)
    if neu and not cur.execute("SELECT storniert FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()["storniert"]:
        cur.execute("INSERT OR IGNORE INTO auf_aufgaben (unternehmen_id, art, bezug_id, titel, erstellt_am) VALUES (?,?,?,?,?)",
                    (int(daten.get("unternehmen_id") or uid()), "neue_bestellung", bestell_id,
                     f"{daten.get('bestellnummer') or daten.get('fremd_id')} – {daten.get('kunde_name') or ''}", zeitstempel()))


def manuell_anlegen(daten, wer, wer_id=""):
    """Von Hand erfasster Auftrag (Telefon, Laden). -> (ok, Meldung, id)"""
    if not str(daten.get("kunde_name") or "").strip():
        return False, "Bitte den Namen der Kundschaft eintragen.", None
    nummer = "M-" + uuid.uuid4().hex[:8].upper()
    d = dict(daten)
    d.update({"quelle": "manuell", "fremd_id": nummer, "bestellnummer": nummer, "bestellt_am": zeitstempel()})
    d.setdefault("posten", [])
    ok, meldung, bid = KB.aufnehmen(d)
    if ok and bid:
        verlauf_schreiben(bid, "angelegt", wer, wer_id, nachher={"quelle": "manuell"}, bemerkung="Von Hand erfasst")
    return ok, meldung, bid


# ------------------------------------------------------------------ Verlauf

def verlauf_schreiben(bestell_id, art, wer="", wer_id="", standort="", vorher=None, nachher=None, bemerkung="", con=None):
    eigene = con is None
    con = con or _con()
    try:
        con.execute("INSERT INTO kb_verlauf (bestellung_id, zeit, art, wer_id, wer, standort, vorher, nachher, bemerkung) VALUES (?,?,?,?,?,?,?,?,?)",
                    (bestell_id, zeitstempel(), art, wer_id or "", wer or "", standort or "",
                     json.dumps(vorher, ensure_ascii=False) if vorher is not None else None,
                     json.dumps(nachher, ensure_ascii=False) if nachher is not None else None, bemerkung or ""))
        if eigene:
            con.commit()
    finally:
        if eigene:
            con.close()


def verlauf(bestell_id):
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT * FROM kb_verlauf WHERE bestellung_id=? ORDER BY id DESC", (bestell_id,)).fetchall()]
    finally:
        con.close()


# ------------------------------------------------------------------ Übersicht und Suche

def _zeile(con, z):
    d = dict(z)
    d["posten"] = [dict(p) for p in con.execute("SELECT * FROM kb_posten WHERE bestellung_id=? ORDER BY id", (d["id"],)).fetchall()]
    d["herkunft"] = herkunft_von(d)
    return d


def status_von(z):
    if z.get("storniert"):
        return "storniert"
    if z.get("abholstatus") == "abgeholt":
        return "abgeholt"
    return "erledigt" if z.get("status") == "erledigt" else "offen"


STATUS_NAMEN = {"offen": "Offen", "abgeholt": "Abgeholt", "erledigt": "Erledigt", "storniert": "Storniert"}
ZAHL_NAMEN = {"offen": "Zahlung offen", "bezahlt": "Bei Abholung bezahlt", "bereits_bezahlt": "Bereits bezahlt"}


# Was der Standort bei der Abholung angeben muss (genau eines): Schlüssel -> (Text, Zahlung, Rechnung gewünscht)
VERMERKE = {
    "bezahlt": ("Kunde hat bezahlt", "bezahlt", False),
    "bereits_bezahlt": ("War schon vorher bezahlt", "bereits_bezahlt", False),
    "rechnung": ("Kunde möchte eine Rechnung", "offen", True),
    "bezahlt_rechnung": ("Hat bezahlt und möchte eine Rechnung", "bezahlt", True),
}


def vermerk_text(e):
    """Zahlung und Rechnungswunsch in einem Satzteil – gleich für Standort und Verwaltung."""
    teile = [ZAHL_NAMEN.get(e.get("zahl_bestaetigt"), "")] if e.get("zahl_bestaetigt") not in (None, "", "offen") else []
    if e.get("rechnung_noetig"):
        teile.append("Rechnung gewünscht")
    return " · ".join(t for t in teile if t) or ZAHL_NAMEN["offen"]


def uebersicht(filter=None, standort=None, mit_kontakt=True, grenze=500):
    """Alle Kundenaufträge des Unternehmens, gefiltert.

    ``standort``: None = Verwaltung (alle), sonst (id, name) – dann nur Aufträge dieses Standorts.
    ``mit_kontakt``: False -> E-Mail und Telefon werden weder durchsucht noch geliefert.
    """
    f = filter or {}
    bed, arg = ["unternehmen_id=?"], [uid()]
    if f.get("bestellt_von"):
        bed.append("substr(COALESCE(bestellt_am, eingegangen_am),1,10) >= ?"); arg.append(f["bestellt_von"])
    if f.get("bestellt_bis"):
        bed.append("substr(COALESCE(bestellt_am, eingegangen_am),1,10) <= ?"); arg.append(f["bestellt_bis"])
    if f.get("abhol_von"):
        bed.append(KB.an_tag("BETWEEN ? AND ?")); arg += [f["abhol_von"], f.get("abhol_bis") or "9999-12-31"] * 2
    elif f.get("abhol_bis"):
        bed.append(KB.an_tag("<= ?")); arg += [f["abhol_bis"]] * 2
    if f.get("produktart"):
        bed.append("produktart=?"); arg.append(f["produktart"])
    if f.get("zahlung"):
        bed.append("zahl_bestaetigt=?"); arg.append(f["zahlung"])
    if f.get("standort_filter"):
        bed.append("lower(standort)=?"); arg.append(f["standort_filter"].strip().lower())
    status = f.get("status")
    if status == "storniert":
        bed.append("storniert=1")
    elif status == "abgeholt":
        bed.append("storniert=0 AND abholstatus='abgeholt'")
    elif status == "offen":
        bed.append("storniert=0 AND abholstatus!='abgeholt' AND status='offen'")
    elif status == "erledigt":
        bed.append("storniert=0 AND (status='erledigt' OR abholstatus='abgeholt')")
    suche = (f.get("suche") or "").strip()
    if suche:
        # Kontaktdaten nur durchsuchbar, wenn das Konto sie sehen darf (sonst ließe sich über die Treffer auf sie schließen)
        felder = ["kunde_name", "bestellnummer", "standort", "abholdatum", "substr(abholdatum,9,2)||'.'||substr(abholdatum,6,2)||'.'||substr(abholdatum,1,4)"] + (["kunde_telefon", "kunde_email"] if mit_kontakt else [])
        bed.append("op_passt(" + "||' '||".join(f"COALESCE({x},'')" for x in felder)
                   + "||' '||COALESCE((SELECT group_concat(COALESCE(p.produkt,'')||' '||COALESCE(p.variante,''), ' ') FROM kb_posten p WHERE p.bestellung_id=kb_bestellungen.id), ''), ?)")
        arg.append(suche)
    if standort is not None:
        sid, sname = standort
        bed.append("lower(standort) IN (?,?) AND standort!=''")
        arg += [str(sid or "").lower(), str(sname or "").lower()]
    con = _con()
    try:
        zeilen = con.execute(f"SELECT * FROM kb_bestellungen WHERE {' AND '.join(bed)} ORDER BY abholdatum DESC, abholzeit, id DESC LIMIT ?",
                             arg + [grenze]).fetchall()
        ergebnis = KB.produktion_ergaenzen(con, [_zeile(con, z) for z in zeilen])
    finally:
        con.close()
    if f.get("herkunft"):
        ergebnis = [e for e in ergebnis if e["herkunft"] == f["herkunft"]]
    if not mit_kontakt:
        for e in ergebnis:
            for k in ("kunde_email", "kunde_adresse", "rohdaten", "interne_notiz"):
                e[k] = ""
    return ergebnis


MONATE = {"jan": 1, "feb": 2, "mär": 3, "maer": 3, "mar": 3, "apr": 4, "mai": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dez": 12}
_DATUM = re.compile(r"(?<![\w-])(?:(\d{4})-(\d{1,2})-(\d{1,2})|(\d{1,2})\s*[./]\s*(\d{1,2})(?:\s*[./]\s*(\d{4}|\d{2})|\.)?|(\d{1,2})\.?\s*([a-zäA-ZÄ]{3,9})\.?(?:\s+(\d{4}))?)(?![\w-])")


def suche_zerlegen(text):
    """Trennt ein Datum aus der Sucheingabe: „Anna 24.12.“ -> ("Anna", "2026-12-24"). Ohne Datum -> (Text, "").

    Erkannt werden 24.12., 24.12.26, 24.12.2026, 2026-12-24, 24. Dezember, heute, morgen, gestern.
    Fehlt das Jahr, gilt das nächstgelegene."""
    text = (text or "").strip()
    basis = date.fromisoformat(heute())
    for wort, tage in (("heute", 0), ("morgen", 1), ("gestern", -1)):
        if text.lower() == wort:
            return "", (basis + timedelta(days=tage)).isoformat()
    for m in _DATUM.finditer(text):
        j1, m1, t1, t2, m2, j2, t3, m3, j3 = m.groups()
        if m3:
            namen = {"januar", "februar", "märz", "maerz", "april", "mai", "juni", "juli", "august", "september", "oktober", "november", "dezember"}
            wort = m3.lower()
            monat = next((z for k, z in MONATE.items() if wort.startswith(k)), 0) if wort in namen or wort in MONATE else 0
        else:
            monat = int(m1 or m2)
        tag, jahr = int(t1 or t2 or t3), j1 or j2 or j3
        jahre = [int(jahr) + (2000 if len(jahr) == 2 else 0)] if jahr else [basis.year - 1, basis.year, basis.year + 1]
        moeglich = []
        for j in jahre:
            try:
                moeglich.append(date(j, monat, tag))
            except ValueError:
                continue
        if moeglich:
            treffer = min(moeglich, key=lambda d: abs((d - basis).days))
            return " ".join((text[:m.start()] + " " + text[m.end():]).split()), treffer.isoformat()
    return text, ""


def suche_standort(standort, text, tag=""):
    """„Kundenauftrag suchen“: Vorname, Nachname, ein Teil davon, Datum oder Auftragsnummer genügt. Nur Aufträge des eigenen Standorts.

    Reihenfolge: Treffer im Namen zuerst, darin kommende Abholungen vor vergangenen, jeweils die nächstgelegene zuerst."""
    rest, erkannt = suche_zerlegen(text)
    tag = tag or erkannt
    liste = uebersicht({"suche": rest, "abhol_von": tag, "abhol_bis": tag}, standort=standort, mit_kontakt=False)
    basis = date.fromisoformat(heute())

    def folge(e):
        try:
            abstand = (date.fromisoformat((e.get("abholdatum") or "")[:10]) - basis).days
        except ValueError:
            abstand = -99999
        im_namen = not rest or 0 <= suchhilfe.rang(e.get("kunde_name") or "", anfrage=rest) < 5
        return (not im_namen, abstand < 0, abs(abstand), KB.zeit_folge(e.get("abholzeit")), e["id"])
    return sorted(liste, key=folge)


def heutige_abholungen(standort, tag=None):
    """Abholungen eines Standorts für einen Tag, nach Uhrzeit sortiert (ohne Uhrzeit gilt 12 Uhr)."""
    tag = tag or heute()
    liste = [e for e in uebersicht({"abhol_von": tag, "abhol_bis": tag}, standort=standort, mit_kontakt=False)
             if not e["storniert"]]
    liste.sort(key=lambda e: (KB.zeit_folge(e.get("abholzeit")), e["id"]))
    return liste


def laden(bestell_id, standort=None, mit_kontakt=True):
    """Ein Auftrag mit Posten und Dokumenten. Standort gesetzt -> nur eigener Standort, sonst None."""
    d = KB.details(bestell_id)
    if not d or int(d.get("unternehmen_id") or 1) != uid():
        return None
    if standort is not None and not standort_passt(d, *standort):
        return None
    d["herkunft"] = herkunft_von(d)
    if not mit_kontakt:
        for k in ("kunde_email", "kunde_adresse", "rohdaten", "interne_notiz"):
            d[k] = ""
    return d


# ------------------------------------------------------------------ Abholung / Zahlung / Rechnung

def _person(pin, standort_id):
    person, fehler, _ = H["pin_zuordnen"](pin, standort_id)
    if not person:
        raise Fehler(fehler or "Die PIN stimmt nicht.")
    return person


def abholung_bestaetigen(bestell_id, standort, pin, abgeholt=True, zahlung="offen", rechnung=False):
    """Der ausführende Mitarbeiter bestätigt mit PIN: abgeholt, Zahlung, Rechnungswunsch (drei getrennte Angaben).

    ``standort``: (id, name) des angemeldeten Standorts. -> Meldung. Wirft ``Fehler``.
    """
    if zahlung not in ZAHL_NAMEN:
        raise Fehler("Unbekannter Zahlungsstatus.")
    e = laden(bestell_id, standort=standort, mit_kontakt=False)
    if not e:
        raise Fehler("Diesen Auftrag gibt es an Ihrem Standort nicht.")
    if e["storniert"]:
        raise Fehler("Dieser Auftrag ist storniert.")
    if abgeholt and zahlung == "offen" and not rechnung:
        raise Fehler("Bitte angeben, ob der Kunde bezahlt hat oder eine Rechnung wünscht.")
    person = _person(pin, standort[0])                 # erst nach der Auftragsprüfung: falsche Aufträge zählen nicht als PIN-Versuch
    jetzt_ = zeitstempel()
    con = _con()
    try:
        with dbk.transaktion(con):
            alt = con.execute("SELECT abholstatus, zahl_bestaetigt, rechnung_noetig FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()
            if abgeholt and alt["abholstatus"] == "abgeholt":
                raise Fehler("Dieser Auftrag wurde bereits als abgeholt gemeldet.")
            if not abgeholt and zahlung == "offen" and not rechnung:
                raise Fehler("Es gibt nichts zu bestätigen.")
            sets, arg = [], []
            if abgeholt:
                sets += ["abholstatus='abgeholt'", "abgeholt_am=?", "abgeholt_von_id=?", "abgeholt_von=?", "abgeholt_standort=?", "status='erledigt'"]
                arg += [jetzt_, person["id"], person["name"], standort[1]]
            if zahlung != "offen":
                sets += ["zahl_bestaetigt=?", "zahl_am=?", "zahl_von_id=?"]
                arg += [zahlung, jetzt_, person["id"]]
            if rechnung and not alt["rechnung_noetig"]:
                sets.append("rechnung_noetig=1")
                con.execute("INSERT OR IGNORE INTO auf_aufgaben (unternehmen_id, art, bezug_id, titel, erstellt_am) VALUES (?,?,?,?,?)",
                            (uid(), "rechnung", bestell_id, f"{e['bestellnummer']} – {e['kunde_name'] or ''}", jetzt_))
            sets.append("geaendert_am=?")
            arg += [jetzt_, bestell_id]
            con.execute(f"UPDATE kb_bestellungen SET {', '.join(sets)} WHERE id=?", arg)
            verlauf_schreiben(bestell_id, "abholung", person["name"], person["id"], standort[1],
                              vorher={"abholstatus": alt["abholstatus"], "zahlung": alt["zahl_bestaetigt"], "rechnung": bool(alt["rechnung_noetig"])},
                              nachher={"abgeholt": bool(abgeholt), "zahlung": zahlung, "rechnung": bool(rechnung)}, con=con)
    finally:
        con.close()
    teile = []
    if abgeholt:
        teile.append("als abgeholt")
    if zahlung != "offen":
        teile.append(ZAHL_NAMEN[zahlung].lower())
    if rechnung:
        teile.append("Rechnung gewünscht")
    return f"Gespeichert von {person['name']}: " + ", ".join(teile) + "."


def rechnung_erledigt(bestell_id, wer):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE kb_bestellungen SET rechnung_erledigt_am=? WHERE id=? AND rechnung_noetig=1", (zeitstempel(), bestell_id))
            con.execute("UPDATE auf_aufgaben SET erledigt_am=?, erledigt_von=? WHERE art='rechnung' AND bezug_id=? AND erledigt_am IS NULL",
                        (zeitstempel(), wer, bestell_id))
            verlauf_schreiben(bestell_id, "rechnung_erledigt", wer, con=con)
    finally:
        con.close()


# ------------------------------------------------------------------ Änderungswünsche

def _zeit_pruefen(felder):
    """Bringt eine neue Abholzeit in die Form 15:30. Was keine Uhrzeit enthält, wird abgelehnt statt unlesbar gespeichert."""
    if felder.get("abholzeit"):
        zeit = KB.zeit_einheitlich(felder["abholzeit"])
        if zeit is None:
            raise Fehler("Die Abholzeit bitte als Uhrzeit eingeben, zum Beispiel 15:30.")
        felder["abholzeit"] = zeit


def zeit_aus_text(w):
    """Uhrzeit, die ein Standort nur in den Text statt in das Feld „Abholzeit“ geschrieben hat. Nur wenn genau eine vorkommt, sonst leer."""
    zeiten = set(KB.uhrzeiten(w["wunsch_text"]))
    return KB.zeit_text(zeiten.pop()) if len(zeiten) == 1 and not w["wunsch"].get("abholzeit") else ""


def aenderung_erfassen(bestell_id, standort, pin, text, felder=None, bemerkung=""):
    """Ein Standort erfasst einen Änderungswunsch. Der Auftrag selbst bleibt unverändert. -> Wunsch-Id."""
    text = (text or "").strip()
    felder = {k: str(v).strip() for k, v in (felder or {}).items() if k in AENDERBARE_NAMEN and str(v).strip() != ""}
    if not text and not felder:
        raise Fehler("Bitte beschreiben, was geändert werden soll.")
    e = laden(bestell_id, standort=standort, mit_kontakt=True)
    if not e:
        raise Fehler("Diesen Auftrag gibt es an Ihrem Standort nicht.")
    if e["storniert"]:
        raise Fehler("Dieser Auftrag ist storniert.")
    person = _person(pin, standort[0])
    original = {k: e.get(k) or "" for k, _ in AENDERBARE_FELDER}
    felder = {k: v for k, v in felder.items() if v != original.get(k, "")}
    if "abholdatum" in felder and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", felder["abholdatum"]):
        raise Fehler("Das Datum bitte als Jahr-Monat-Tag eingeben (2026-12-24).")
    _zeit_pruefen(felder)
    if not text and not felder:
        raise Fehler("Es wurde nichts Neues angegeben.")
    con = _con()
    try:
        with dbk.transaktion(con):
            cur = con.execute("INSERT INTO kb_aenderungswuensche (bestellung_id, original, wunsch_text, wunsch, mitarbeiter_id, mitarbeiter, standort, erfasst_am, bemerkung) VALUES (?,?,?,?,?,?,?,?,?)",
                              (bestell_id, json.dumps(original, ensure_ascii=False), text, json.dumps(felder, ensure_ascii=False),
                               person["id"], person["name"], standort[1], zeitstempel(), (bemerkung or "").strip()))
            wid = cur.lastrowid
            con.execute("INSERT OR IGNORE INTO auf_aufgaben (unternehmen_id, art, bezug_id, titel, erstellt_am) VALUES (?,?,?,?,?)",
                        (uid(), "aenderung", wid, f"{e['bestellnummer']} – {standort[1]}", zeitstempel()))
            verlauf_schreiben(bestell_id, "aenderungswunsch", person["name"], person["id"], standort[1], nachher={"text": text, "felder": felder}, con=con)
    finally:
        con.close()
    return wid


def wuensche(status=None, bestell_id=None):
    bed, arg = ["k.unternehmen_id=?"], [uid()]
    if status:
        bed.append("w.status=?"); arg.append(status)
    if bestell_id:
        bed.append("w.bestellung_id=?"); arg.append(bestell_id)
    con = _con()
    try:
        liste = []
        for z in con.execute(f"SELECT w.*, k.bestellnummer, k.kunde_name FROM kb_aenderungswuensche w JOIN kb_bestellungen k ON k.id=w.bestellung_id WHERE {' AND '.join(bed)} ORDER BY w.id DESC", arg).fetchall():
            d = dict(z)
            d["original"] = json.loads(d["original"] or "{}")
            d["wunsch"] = json.loads(d["wunsch"] or "{}")
            liste.append(d)
        return liste
    finally:
        con.close()


# ------------------------------------------------------------------ Sperre je Auftrag, Warteschlange, Nacharbeit

import contextlib


@contextlib.contextmanager
def _auftrag_sperre(bestell_id):
    """Nur ein Bearbeiter gleichzeitig ändert Termin, Geräte oder Stornierung eines Auftrags (auch über mehrere Prozesse)."""
    bis = (datetime.now() + timedelta(seconds=SPERRE_SEKUNDEN)).strftime("%Y-%m-%d %H:%M:%S")
    con = _con()
    try:
        with dbk.transaktion(con):
            n = con.execute("UPDATE kb_bestellungen SET sperre_bis=? WHERE id=? AND unternehmen_id=? AND (sperre_bis IS NULL OR sperre_bis<?)",
                            (bis, bestell_id, uid(), zeitstempel())).rowcount
    finally:
        con.close()
    if n != 1:
        raise Fehler("Dieser Auftrag wird gerade von jemand anderem bearbeitet. Bitte kurz warten und die Seite neu laden.")
    try:
        yield
    finally:
        con = _con()
        try:
            with dbk.transaktion(con):
                con.execute("UPDATE kb_bestellungen SET sperre_bis=NULL WHERE id=?", (bestell_id,))
        finally:
            con.close()


def nacharbeit_anlegen(art, bestell_id, bestellnummer, daten=None, fehler=""):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("INSERT INTO auf_nacharbeit (unternehmen_id, art, bestell_id, bestellnummer, daten, letzter_fehler, erstellt_am, naechster_versuch) VALUES (?,?,?,?,?,?,?,?)",
                        (uid(), art, bestell_id, bestellnummer, json.dumps(daten or {}, ensure_ascii=False), str(fehler)[:300], zeitstempel(), zeitstempel()))
    finally:
        con.close()


def nacharbeit_verarbeiten(alle=False):
    """Arbeitet offene Gerätebuchungs-Nacharbeiten ab (Freigeben nach Stornierung, Termin zurückbuchen). -> (erledigt, noch offen)"""
    ops = H.get("onlineshop")
    con = _con()
    try:
        sql = "SELECT * FROM auf_nacharbeit WHERE erledigt_am IS NULL" + ("" if alle else " AND unternehmen_id=?")
        zeilen = con.execute(sql, () if alle else (uid(),)).fetchall()
    finally:
        con.close()
    erledigt = 0
    for z in zeilen:
        fehler, ok = "", False
        try:
            d = json.loads(z["daten"] or "{}")
            if ops is None:
                fehler = "Shop-Modul nicht erreichbar."
            elif z["art"] == "geraete_freigeben":
                con = _con()
                try:
                    k = con.execute("SELECT storniert FROM kb_bestellungen WHERE id=?", (z["bestell_id"],)).fetchone()
                finally:
                    con.close()
                if k is None or k["storniert"]:
                    ops.geraete_freigeben(z["bestellnummer"])
                ok = True
            elif z["art"] == "termin_zurueck":
                ok, meldung, _ = ops.reservierung_umbuchen(z["bestellnummer"], d.get("tag"))
                fehler = "" if ok else meldung
        except Exception as exc:
            fehler = str(exc)
        con = _con()
        try:
            with dbk.transaktion(con):
                if ok:
                    con.execute("UPDATE auf_nacharbeit SET erledigt_am=?, letzter_fehler=NULL WHERE id=?", (zeitstempel(), z["id"]))
                else:
                    con.execute("UPDATE auf_nacharbeit SET versuche=versuche+1, letzter_fehler=? WHERE id=?", (fehler[:300], z["id"]))
        finally:
            con.close()
        erledigt += 1 if ok else 0
    return erledigt, len(zeilen) - erledigt


WARTEZEIT_MINUTEN = (1, 2, 5, 10, 30, 60, 120)


def aktualisierung_anfordern(c, bestell_id, grund, unternehmen_id=None):
    """Merkt dauerhaft vor, dass die Folgearbeiten dieses Auftrags (Produktionsaufgaben) abzugleichen sind.

    ``c`` ist die Verbindung oder der Cursor der laufenden Transaktion: Auftrag und Vormerkung werden gemeinsam gespeichert oder gar nicht."""
    c.execute("""INSERT INTO auf_aktualisierung (bestell_id, unternehmen_id, grund, version, status, versuche, angefordert_am, naechster_versuch)
                 VALUES (?,?,?,1,'offen',0,?,?)
                 ON CONFLICT(bestell_id) DO UPDATE SET version=version+1, status='offen', grund=excluded.grund, versuche=0,
                 letzter_fehler=NULL, naechster_versuch=excluded.naechster_versuch, erledigt_am=NULL""",
              (bestell_id, unternehmen_id or uid(), grund, zeitstempel(), zeitstempel()))


def aktualisierung_verarbeiten(bestell_id=None, nur_faellige=False, alle=False):
    """Führt offene Abgleiche aus. Fehler werden festgehalten und später wiederholt; ändert sich der Auftrag währenddessen, bleibt er offen.
    -> (erledigt, fehlgeschlagen)"""
    if not AKTUALISIERER:
        return 0, 0
    con = _con()
    try:
        sql, par = "SELECT * FROM auf_aktualisierung WHERE status='offen'", []
        if bestell_id:
            sql += " AND bestell_id=?"
            par.append(bestell_id)
        if not alle:
            sql += " AND unternehmen_id=?"
            par.append(uid())
        if nur_faellige:
            sql += " AND (naechster_versuch IS NULL OR naechster_versuch<=?)"
            par.append(zeitstempel())
        zeilen = con.execute(sql, par).fetchall()
    finally:
        con.close()
    ok_n = fehl_n = 0
    for z in zeilen:
        fehler = ""
        for f in list(AKTUALISIERER):
            try:
                f(z["bestell_id"], z["unternehmen_id"])
            except Exception as exc:
                fehler = f"{getattr(f, '__name__', 'Abgleich')}: {exc}"
                break
        con = _con()
        try:
            with dbk.transaktion(con):
                if not fehler:
                    n = con.execute("UPDATE auf_aktualisierung SET status='erledigt', erledigt_am=?, letzter_fehler=NULL WHERE bestell_id=? AND version=?",
                                    (zeitstempel(), z["bestell_id"], z["version"])).rowcount
                    ok_n += 1
                else:
                    versuche = z["versuche"] + 1
                    warte = WARTEZEIT_MINUTEN[min(versuche - 1, len(WARTEZEIT_MINUTEN) - 1)] if versuche <= len(WARTEZEIT_MINUTEN) else 180
                    con.execute("UPDATE auf_aktualisierung SET versuche=?, letzter_fehler=?, naechster_versuch=? WHERE bestell_id=? AND version=?",
                                (versuche, fehler[:300], (datetime.now() + timedelta(minutes=warte)).strftime("%Y-%m-%d %H:%M:%S"), z["bestell_id"], z["version"]))
                    fehl_n += 1
        finally:
            con.close()
    return ok_n, fehl_n


def aktualisierung_fehler():
    """Offene Abgleiche mit Fehlermeldung (für Verwaltung und Dashboard)."""
    con = _con()
    try:
        return [dict(z) for z in con.execute(
            "SELECT a.bestell_id, a.grund, a.versuche, a.letzter_fehler, a.angefordert_am, k.bestellnummer FROM auf_aktualisierung a "
            "LEFT JOIN kb_bestellungen k ON k.id=a.bestell_id WHERE a.status='offen' AND a.letzter_fehler IS NOT NULL AND a.unternehmen_id=? ORDER BY a.angefordert_am", (uid(),)).fetchall()]
    finally:
        con.close()


_hilfsfaden = {"thread": None}


def hintergrund_starten(sekunden=30):
    """Ein einziger Hilfsfaden wiederholt Gerätenacharbeit und Produktionsabgleiche (harmlos mehrfach aufrufbar)."""
    import threading
    import time
    if _hilfsfaden["thread"] and _hilfsfaden["thread"].is_alive():
        return

    def lauf():
        while True:
            time.sleep(sekunden)
            try:
                aktualisierung_verarbeiten(nur_faellige=True, alle=True)
                nacharbeit_verarbeiten(alle=True)
            except Exception as exc:
                print("Aufträge: Hintergrundarbeit:", exc, flush=True)
    t = threading.Thread(target=lauf, name="auftraege-wiederholer", daemon=True)
    _hilfsfaden["thread"] = t
    t.start()


def _nachlauf(bid):
    """Direkt nach einer Änderung: Abgleich sofort versuchen. Fehler bleiben in der Warteschlange und brechen nichts ab."""
    try:
        aktualisierung_verarbeiten(bestell_id=bid)
    except Exception as exc:
        print("Aufträge: Abgleich:", exc, flush=True)


# ------------------------------------------------------------------ Änderungswünsche entscheiden

def aenderung_entscheiden(wunsch_id, entscheidung, wer, kommentar="", bearbeitet=None, ohne_feld=True):
    """Genehmigen (optional mit Bearbeitung) oder ablehnen. Nur Genehmigtes ändert den Auftrag; das Original bleibt im Verlauf.

    Gleichzeitige Entscheidungen: Der Wunsch wird zuerst atomar „in Bearbeitung“ genommen (nur einer gewinnt), der Auftrag ist
    währenddessen gesperrt. Misslingt später etwas, wird alles zurückgesetzt; schlägt auch das Zurückbuchen eines Mietgeräts fehl,
    entsteht eine dauerhafte, sichtbare Nacharbeit (nichts geht unbemerkt verloren). Es wird KEINE E-Mail an die Kundschaft verschickt.
    ``ohne_feld=False``: Eine Genehmigung, die im Auftrag nichts ändern würde, wird abgewiesen und der Wunsch bleibt offen."""
    if entscheidung not in ("genehmigt", "abgelehnt"):
        raise Fehler("Unbekannte Entscheidung.")
    con = _con()
    try:
        w = con.execute("SELECT w.*, k.bestellnummer, k.quelle, k.unternehmen_id FROM kb_aenderungswuensche w JOIN kb_bestellungen k ON k.id=w.bestellung_id WHERE w.id=?", (wunsch_id,)).fetchone()
    finally:
        con.close()
    if not w or int(w["unternehmen_id"] or 1) != uid():
        raise Fehler("Diesen Änderungswunsch gibt es nicht.")
    bid = w["bestellung_id"]
    with _auftrag_sperre(bid):
        con = _con()
        try:        # atomar beanspruchen: Wer hier zuerst ist, entscheidet; alle anderen bekommen eine klare Meldung
            with dbk.transaktion(con):
                n = con.execute("UPDATE kb_aenderungswuensche SET status='in_arbeit', entschieden_von=?, entschieden_am=? WHERE id=? AND status='offen'",
                                (wer, zeitstempel(), wunsch_id)).rowcount
        finally:
            con.close()
        if n != 1:
            raise Fehler("Dieser Änderungswunsch wurde schon entschieden oder wird gerade bearbeitet.")
        try:
            meldung = _entscheiden_ausfuehren(w, wunsch_id, entscheidung, wer, kommentar, bearbeitet, ohne_feld)
        except BaseException:
            con = _con()
            try:
                with dbk.transaktion(con):
                    con.execute("UPDATE kb_aenderungswuensche SET status='offen', entschieden_von=NULL, entschieden_am=NULL WHERE id=? AND status='in_arbeit'", (wunsch_id,))
            finally:
                con.close()
            raise
    _nachlauf(bid)
    return meldung


def _entscheiden_ausfuehren(w, wunsch_id, entscheidung, wer, kommentar, bearbeitet, ohne_feld=True):
    bid = w["bestellung_id"]
    if entscheidung == "abgelehnt":
        con = _con()
        try:
            with dbk.transaktion(con):
                con.execute("UPDATE kb_aenderungswuensche SET status='abgelehnt', entschieden_am=?, entschieden_von=?, kommentar=? WHERE id=?",
                            (zeitstempel(), wer, kommentar, wunsch_id))
                con.execute("UPDATE auf_aufgaben SET erledigt_am=?, erledigt_von=? WHERE art='aenderung' AND bezug_id=?", (zeitstempel(), wer, wunsch_id))
                verlauf_schreiben(bid, "aenderung_abgelehnt", wer, bemerkung=kommentar, con=con)
        finally:
            con.close()
        return "Änderungswunsch abgelehnt. Der Auftrag bleibt unverändert."

    felder = dict(json.loads(w["wunsch"] or "{}"))
    if bearbeitet is not None:
        felder = {k: str(v).strip() for k, v in bearbeitet.items()
                  if k in AENDERBARE_NAMEN and (str(v).strip() != "" or k == "abholzeit")}          # Zeit geleert: wieder „ab 12 Uhr“
    e = KB.details(bid)
    if e.get("storniert") if isinstance(e, dict) else False:
        raise Fehler("Der Auftrag ist storniert. Bitte zuerst die Stornierung zurücknehmen.")
    vorher = {k: (e.get(k) or "") for k in felder}
    felder = {k: v for k, v in felder.items() if v != vorher[k]}
    _zeit_pruefen(felder)
    felder = {k: v for k, v in felder.items() if v != vorher[k]}
    vorher = {k: vorher[k] for k in felder}
    if not felder and not ohne_feld:
        raise Fehler("Noch nicht genehmigt: Im Auftrag würde sich dadurch nichts ändern. Bitte die neue Angabe in das passende Feld eintragen "
                     "(zum Beispiel Abholzeit) oder „Ohne Änderung der Felder abschließen“ ankreuzen.")
    if "abholdatum" in felder and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", felder["abholdatum"]):
        raise Fehler("Das Datum bitte als Jahr-Monat-Tag eingeben (2026-12-24).")

    umgebucht_von = None
    felder_extra = {}
    if "abholdatum" in felder and e.get("rueckgabe") and (e.get("bestellnummer") or "").startswith("OPS-"):
        ops = H.get("onlineshop")
        if ops is None:
            raise Fehler("Der Shop ist nicht erreichbar – Terminänderung für Mietgeräte nicht möglich.")
        ok, meldung, rueck = ops.reservierung_umbuchen(e["bestellnummer"], felder["abholdatum"])
        if not ok:
            raise Fehler(f"Der neue Termin ist nicht möglich: {meldung}")
        umgebucht_von = e.get("abholdatum")
        felder_extra = {"rueckgabe": rueck}

    con = _con()
    try:
        with dbk.transaktion(con):
            sets = [f"{k}=?" for k in list(felder) + list(felder_extra)] + ["sync_geschuetzt=1", "geaendert_am=?"]
            arg = list(felder.values()) + list(felder_extra.values()) + [zeitstempel(), bid]
            if con.execute(f"UPDATE kb_bestellungen SET {', '.join(sets)} WHERE id=? AND storniert=0", arg).rowcount != 1:
                raise Fehler("Der Auftrag wurde inzwischen storniert. Die Änderung wurde nicht übernommen.")
            if con.execute("SELECT name FROM sqlite_master WHERE name='shop_bestellungen'").fetchone():
                for k in ("abholdatum", "abholzeit"):
                    if k in felder:
                        con.execute(f"UPDATE shop_bestellungen SET {k}=? WHERE bestellnummer=?", (felder[k], w["bestellnummer"]))
            con.execute("UPDATE kb_aenderungswuensche SET status='genehmigt', entschieden_am=?, entschieden_von=?, kommentar=?, angewendet=? WHERE id=?",
                        (zeitstempel(), wer, kommentar, json.dumps(felder, ensure_ascii=False), wunsch_id))
            con.execute("UPDATE auf_aufgaben SET erledigt_am=?, erledigt_von=? WHERE art='aenderung' AND bezug_id=?", (zeitstempel(), wer, wunsch_id))
            verlauf_schreiben(bid, "aenderung_genehmigt", wer, vorher=vorher, nachher=felder, bemerkung=kommentar, con=con)
            aktualisierung_anfordern(con, bid, "aenderung", uid())          # gemeinsam mit der Änderung gespeichert
    except BaseException as fehler:
        if umgebucht_von and H.get("onlineshop"):
            rueck_ok = False
            try:
                rueck_ok = bool(H["onlineshop"].reservierung_umbuchen(e["bestellnummer"], umgebucht_von)[0])
            except Exception:
                rueck_ok = False
            if not rueck_ok:         # Rückbuchung misslungen: nicht unbemerkt lassen
                nacharbeit_anlegen("termin_zurueck", bid, e["bestellnummer"], {"tag": umgebucht_von}, str(fehler))
                raise Fehler(f"Die Änderung wurde nicht übernommen, aber der Gerätetermin konnte noch nicht zurückgebucht werden. "
                             f"Das ist als offene Aufgabe vermerkt und wird wiederholt. ({fehler})")
        raise
    finally:
        con.close()
    for haken in list(AENDERUNGS_HAKEN):
        try:
            haken({"bestell_id": bid, "bestellnummer": w["bestellnummer"], "vorher": vorher, "nachher": felder, "wer": wer})
        except Exception as fehler:
            print("Änderungshaken fehlgeschlagen:", fehler, flush=True)
    return f"Änderung übernommen: {aenderung_text(felder)}." if felder else "Gespeichert. Im Auftrag wurde nichts geändert."


def aenderung_text(felder):
    """Was geändert wurde, in Worten. Kundendaten nur als Feldname, weil der Text auch in der Adresszeile steht."""
    teile = []
    for k, v in felder.items():
        if k == "abholdatum":
            v = ".".join(reversed(v.split("-")))
        elif k == "abholzeit":
            v = v or KB.ZEIT_GENERELL
        teile.append(AENDERBARE_NAMEN.get(k, k) + (f" {v}" if k in ("abholdatum", "abholzeit") else ""))
    return ", ".join(teile)


# ------------------------------------------------------------------ Direkt im Auftrag ändern (Auftragsakte)

def _zahl_aus_text(text, name, minimum=None):
    t = str(text or "").strip().replace(" ", "").replace("€", "")
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        z = float(t)
    except ValueError:
        raise Fehler(f"{name}: bitte eine Zahl eintragen.")
    if z != z or abs(z) > 1_000_000 or (minimum is not None and z < minimum):
        raise Fehler(f"{name}: dieser Wert ist nicht möglich.")
    return z


def direkt_aendern(bestell_id, felder, wer):
    """Kontaktdaten, Termin und Sonderwunsch direkt im Auftrag ändern (ohne Änderungswunsch eines Standorts).

    Nutzt dieselbe geprüfte Ausführung wie eine genehmigte Änderung: Terminumbuchung von Mietgeräten, Verlauf mit vorher/nachher,
    Vormerkung für den Produktionsabgleich. Preise ändern sich dabei nie."""
    e = laden(bestell_id)
    if not e:
        raise Fehler("Diesen Auftrag gibt es nicht.")
    felder = {k: str(v).strip() for k, v in felder.items() if k in AENDERBARE_NAMEN}
    if "kunde_name" in felder and not felder["kunde_name"]:
        raise Fehler("Der Name der Kundschaft darf nicht leer sein.")
    w = {"bestellung_id": bestell_id, "wunsch": "{}", "bestellnummer": e["bestellnummer"]}
    with _auftrag_sperre(bestell_id):
        meldung = _entscheiden_ausfuehren(w, 0, "genehmigt", wer, "Direkt im Auftrag geändert", felder)
    _nachlauf(bestell_id)
    return meldung


def posten_aendern(bestell_id, zeilen, neu, entfernen, summe, wer):
    """Größe/Variante, Menge, Dekowunsch (Hinweis) und Bezeichnung der Posten ändern, Posten hinzufügen oder entfernen.

    Preise bleiben, wie sie sind: nur ein ausdrücklich eingetragener neuer Preis (neuer Posten, Feld „Summe“) ändert etwas.
    Alles steht mit vorher/nachher im Verlauf; die Produktionsaufgaben werden über die Warteschlange abgeglichen."""
    e = laden(bestell_id)
    if not e:
        raise Fehler("Diesen Auftrag gibt es nicht.")
    if e.get("storniert"):
        raise Fehler("Der Auftrag ist storniert. Bitte zuerst die Stornierung zurücknehmen.")
    entfernen = set(entfernen or [])
    vorher, nachher = {}, {}
    with _auftrag_sperre(bestell_id):
        con = _con()
        try:
            with dbk.transaktion(con):
                vorhanden = {z["id"]: dict(z) for z in con.execute("SELECT * FROM kb_posten WHERE bestellung_id=? ORDER BY id", (bestell_id,)).fetchall()}
                verbleibend = len([i for i in vorhanden if i not in entfernen]) + (1 if (neu or {}).get("produkt", "").strip() else 0)
                if vorhanden and verbleibend < 1:
                    raise Fehler("Ein Auftrag braucht mindestens einen Posten.")
                for pid, f in (zeilen or {}).items():
                    if pid not in vorhanden or pid in entfernen:
                        continue
                    alt = vorhanden[pid]
                    werte = {"produkt": str(f.get("produkt", "")).strip() or alt["produkt"],      # fehlt ein Feld im Formular, bleibt der bisherige Wert
                             "variante": str(f["variante"]).strip() if "variante" in f else str(alt["variante"] or ""),
                             "menge": _zahl_aus_text(f.get("menge", alt["menge"]), "Menge", 0.0001),
                             "hinweis": str(f["hinweis"]).strip() if "hinweis" in f else str(alt["hinweis"] or "")}
                    if "abholdatum" in f:
                        roh = str(f["abholdatum"]).strip()
                        werte["abholdatum"] = _tag_oder_leer(roh)
                        if roh and not werte["abholdatum"]:
                            raise Fehler("Bitte einen gültigen Abholtag eintragen.")
                        if werte["abholdatum"] == (e.get("abholdatum") or ""):
                            werte["abholdatum"] = ""                 # gleicher Tag wie der Auftrag: der Artikel folgt ihm
                    if len(werte["produkt"]) > 200 or len(werte["variante"]) > 200 or len(werte["hinweis"]) > 2000:
                        raise Fehler("Ein Text ist zu lang.")
                    geaendert = {k: v for k, v in werte.items()
                                 if (abs(float(alt["menge"] or 0) - v) > 1e-9 if k == "menge" else str(alt.get(k) or "") != v)}
                    if geaendert:
                        con.execute(f"UPDATE kb_posten SET {', '.join(k + '=?' for k in geaendert)} WHERE id=? AND bestellung_id=?", list(geaendert.values()) + [pid, bestell_id])
                        vorher[f"Posten {alt['produkt']}"] = {k: alt.get(k) for k in geaendert}
                        nachher[f"Posten {alt['produkt']}"] = geaendert
                for pid in entfernen:
                    if pid in vorhanden:
                        con.execute("DELETE FROM kb_posten WHERE id=? AND bestellung_id=?", (pid, bestell_id))
                        a = vorhanden[pid]
                        vorher[f"Posten {a['produkt']}"] = {"variante": a["variante"], "menge": a["menge"], "gesamtpreis": a["gesamtpreis"], "hinweis": a["hinweis"]}
                        nachher[f"Posten {a['produkt']}"] = "entfernt"
                if neu and str(neu.get("produkt", "")).strip():
                    menge = _zahl_aus_text(neu.get("menge") or "1", "Menge", 0.0001)
                    preis = _zahl_aus_text(neu.get("preis") or "0", "Preis", 0)
                    n = {"produkt": str(neu["produkt"]).strip()[:200], "variante": str(neu.get("variante", "")).strip()[:200], "menge": menge,
                         "gesamtpreis": preis, "hinweis": str(neu.get("hinweis", "")).strip()[:2000]}
                    con.execute("INSERT INTO kb_posten (bestellung_id, produkt, variante, menge, einzelpreis, gesamtpreis, hinweis) VALUES (?,?,?,?,?,?,?)",
                                (bestell_id, n["produkt"], n["variante"], menge, round(preis / menge, 2), preis, n["hinweis"]))
                    nachher[f"Neuer Posten {n['produkt']}"] = n
                if str(summe or "").strip():
                    neue_summe = _zahl_aus_text(summe, "Summe", 0)
                    if abs(float(e.get("summe") or 0) - neue_summe) > 0.004:
                        con.execute("UPDATE kb_bestellungen SET summe=? WHERE id=? AND unternehmen_id=?", (neue_summe, bestell_id, uid()))
                        vorher["Summe"], nachher["Summe"] = e.get("summe"), neue_summe
                if not vorher and not nachher:
                    return "Es gab nichts zu ändern."
                con.execute("UPDATE kb_bestellungen SET sync_geschuetzt=1, geaendert_am=? WHERE id=? AND unternehmen_id=?", (zeitstempel(), bestell_id, uid()))
                verlauf_schreiben(bestell_id, "posten_geaendert", wer, vorher=vorher, nachher=nachher, bemerkung="Direkt im Auftrag geändert", con=con)
                aktualisierung_anfordern(con, bestell_id, "aenderung", uid())
        finally:
            con.close()
    _nachlauf(bestell_id)
    return "Gespeichert. Preise haben sich nicht von selbst geändert; die Produktion wird angepasst."


# ------------------------------------------------------------------ Stornierung

def stornieren(bestell_id, wer, grund=""):
    """Storniert einen Auftrag. Das Kennzeichen wird atomar gesetzt (zweimal geht nicht); die Geräte danach freigegeben.
    Misslingt die Freigabe, bleibt eine dauerhafte, sichtbare Nacharbeit (Geräte sind dann länger blockiert, nie doppelt vergeben)."""
    e = laden(bestell_id)
    if not e:
        raise Fehler("Diesen Auftrag gibt es nicht.")
    with _auftrag_sperre(bestell_id):
        con = _con()
        try:
            with dbk.transaktion(con):
                if con.execute("UPDATE kb_bestellungen SET storniert=1, sync_geschuetzt=1, geaendert_am=? WHERE id=? AND storniert=0 AND unternehmen_id=?",
                               (zeitstempel(), bestell_id, uid())).rowcount != 1:
                    raise Fehler("Schon storniert.")
                verlauf_schreiben(bestell_id, "storniert", wer, bemerkung=grund, con=con)
                aktualisierung_anfordern(con, bestell_id, "storniert", uid())
        finally:
            con.close()
        freigegeben, hinweis = 0, ""
        if H.get("onlineshop") and (e.get("bestellnummer") or "").startswith("OPS-"):
            try:
                freigegeben = H["onlineshop"].geraete_freigeben(e["bestellnummer"])
            except Exception as exc:
                nacharbeit_anlegen("geraete_freigeben", bestell_id, e["bestellnummer"], {}, str(exc))
                hinweis = " ACHTUNG: Die Mietgeräte konnten noch nicht freigegeben werden. Das ist als offene Aufgabe vermerkt und wird wiederholt."
    _nachlauf(bestell_id)
    return f"Auftrag storniert.{' Geräte wieder frei: ' + str(freigegeben) + '.' if freigegeben else ''}{hinweis}"


def wiederherstellen(bestell_id, wer):
    e = laden(bestell_id)
    if not e or not e["storniert"]:
        raise Fehler("Dieser Auftrag ist nicht storniert.")
    with _auftrag_sperre(bestell_id):
        shop = H.get("onlineshop") and (e.get("bestellnummer") or "").startswith("OPS-")
        if shop:
            ok, meldung = H["onlineshop"].geraete_wieder_reservieren(e["bestellnummer"])
            if not ok:
                raise Fehler(f"Zurücknehmen nicht möglich: {meldung}")
        con = _con()
        try:
            with dbk.transaktion(con):
                if con.execute("UPDATE kb_bestellungen SET storniert=0, geaendert_am=? WHERE id=? AND storniert=1 AND unternehmen_id=?",
                               (zeitstempel(), bestell_id, uid())).rowcount != 1:
                    raise Fehler("Die Stornierung wurde inzwischen schon zurückgenommen.")
                verlauf_schreiben(bestell_id, "wiederhergestellt", wer, con=con)
                aktualisierung_anfordern(con, bestell_id, "wiederhergestellt", uid())
        except BaseException as fehler:
            if shop:                 # Geräte waren schon wieder reserviert, der Auftrag aber nicht: wieder freigeben
                try:
                    H["onlineshop"].geraete_freigeben(e["bestellnummer"])
                except Exception as exc:
                    nacharbeit_anlegen("geraete_freigeben", bestell_id, e["bestellnummer"], {}, str(exc))
                    raise Fehler("Die Stornierung wurde nicht zurückgenommen, die Geräte konnten aber noch nicht wieder freigegeben werden. "
                                 "Das ist als offene Aufgabe vermerkt und wird wiederholt.")
            raise
        finally:
            con.close()
    _nachlauf(bestell_id)
    return "Stornierung zurückgenommen."


def standort_setzen(bestell_id, standort_name, wer):
    sid, sname = _standort_ids(standort_name)
    con = _con()
    try:
        with dbk.transaktion(con):
            alt = con.execute("SELECT standort FROM kb_bestellungen WHERE id=?", (bestell_id,)).fetchone()
            con.execute("UPDATE kb_bestellungen SET standort=?, sync_geschuetzt=1 WHERE id=?", (sname or "", bestell_id))
            verlauf_schreiben(bestell_id, "standort", wer, vorher=alt["standort"] if alt else "", nachher=sname, con=con)
            aktualisierung_anfordern(con, bestell_id, "standort", uid())
    finally:
        con.close()
    _nachlauf(bestell_id)


# ------------------------------------------------------------------ Aufgaben (Dashboard)

# Erledigte, stornierte oder abgeholte Aufträge sind nicht mehr neu, auch wenn sie niemand gedruckt oder abgelegt hat.
_NOCH_NEU = ("NOT EXISTS (SELECT 1 FROM kb_bestellungen WHERE kb_bestellungen.id=a.bezug_id AND "
             "(storniert=1 OR abholstatus='abgeholt' OR status!='offen'))")


def seit_text(zeit):
    """Eingang in Worten: vor 12 Minuten, vor 2 Stunden, gestern um 18:40 Uhr, am 28.12. um 09:15 Uhr."""
    try:
        t = datetime.strptime(str(zeit or "")[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return ""
    minuten = int((jetzt() - t).total_seconds() // 60)
    if minuten < 1:
        return "gerade eben"
    if minuten < 60:
        return f"vor {minuten} Minute{'n' if minuten != 1 else ''}"
    if t.date() == jetzt().date():
        return f"vor {minuten // 60} Stunde{'n' if minuten // 60 != 1 else ''}"
    tag = "gestern" if t.date() == jetzt().date() - timedelta(days=1) else f"am {t:%d.%m.}"
    return f"{tag} um {t:%H:%M} Uhr"


def neue_auftraege():
    """{Auftrag: {"seit", "seit_text", "angesehen"}} – eingegangen, aber noch nicht gedruckt oder abgelegt. Ohne zeitliche Grenze."""
    con = _con()
    try:
        return {z["bezug_id"]: {"seit": z["erstellt_am"], "seit_text": seit_text(z["erstellt_am"]), "angesehen": bool(z["angesehen_am"])} for z in con.execute(
            f"SELECT a.* FROM auf_aufgaben a WHERE a.unternehmen_id=? AND a.art='neue_bestellung' AND a.erledigt_am IS NULL AND {_NOCH_NEU}", (uid(),)).fetchall()}
    finally:
        con.close()


def neu_angesehen(bestell_id, wer):
    """Erstes Öffnen festhalten. Der Auftrag bleibt neu, bis er gedruckt oder abgelegt ist. Aufrufer prüft, dass das Konto ihn sehen darf."""
    con = _con()
    try:
        offen = con.execute("SELECT 1 FROM auf_aufgaben WHERE art='neue_bestellung' AND bezug_id=? AND unternehmen_id=? AND erledigt_am IS NULL AND angesehen_am IS NULL",
                            (bestell_id, uid())).fetchone()
        if offen:        # nur beim ersten Mal schreiben, nicht bei jedem Öffnen
            with dbk.transaktion(con):
                con.execute("UPDATE auf_aufgaben SET angesehen_am=?, angesehen_von=? WHERE art='neue_bestellung' AND bezug_id=? AND unternehmen_id=? AND angesehen_am IS NULL",
                            (zeitstempel(), wer, bestell_id, uid()))
    finally:
        con.close()


def aufgaben_offen():
    """Offene fachliche Punkte und zeitlich begrenzte Hinweise auf neue Bestellungen. Keine Kundenmail-Aufgaben.
    Ein auf Standorte beschränktes Konto bekommt nur Punkte zu Aufträgen, die es sehen darf (Titel enthalten Kundennamen)."""
    import zugriffsstandorte as zst
    con = _con()

    def fremd(bestell_id):      # kb_bestellungen ist für beschränkte Konten bereits auf ihre Standorte gefiltert
        return zst.eingeschraenkt() and not con.execute("SELECT 1 FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bestell_id, uid())).fetchone()
    try:
        liste = []
        for z in con.execute("SELECT a.* FROM auf_aufgaben a WHERE a.unternehmen_id=? AND a.erledigt_am IS NULL "
                             "AND a.art NOT IN ('mail_unklar','mailversand') "
                             f"AND (a.art!='neue_bestellung' OR {_NOCH_NEU}) ORDER BY a.id", (uid(),)).fetchall():
            ziel = {"neue_bestellung": f"/admin/auftrag?id={z['bezug_id']}", "rechnung": f"/admin/auftrag?id={z['bezug_id']}"}.get(z["art"])
            if z["art"] == "aenderung":
                w = con.execute("SELECT bestellung_id FROM kb_aenderungswuensche WHERE id=?", (z["bezug_id"],)).fetchone()
                ziel = f"/admin/auftrag?id={w['bestellung_id']}#aenderungen" if w else "/admin/auftraege"
                if fremd(w["bestellung_id"] if w else 0):
                    continue
            elif fremd(z["bezug_id"]):
                continue
            liste.append({"art": z["art"], "name": AUFGABEN_ARTEN.get(z["art"], z["art"]), "titel": z["titel"] or "", "seit": z["erstellt_am"], "ziel": ziel or "/admin/auftraege"})
        for z in con.execute("SELECT id, bestell_id, bestellnummer, art, letzter_fehler, erstellt_am FROM auf_nacharbeit WHERE unternehmen_id=? AND erledigt_am IS NULL", (uid(),)).fetchall():
            if fremd(z["bestell_id"]):
                continue
            liste.append({"art": "nacharbeit", "name": AUFGABEN_ARTEN["nacharbeit"], "titel": f"{z['bestellnummer']}: {z['letzter_fehler'] or 'wartet auf Wiederholung'}", "seit": z["erstellt_am"],
                          "ziel": f"/admin/auftrag?id={z['bestell_id']}" if z["bestell_id"] else "/admin/offene-punkte"})
        for z in con.execute("SELECT a.bestell_id, a.letzter_fehler, a.angefordert_am, k.bestellnummer FROM auf_aktualisierung a LEFT JOIN kb_bestellungen k ON k.id=a.bestell_id "
                             "WHERE a.status='offen' AND a.letzter_fehler IS NOT NULL AND a.unternehmen_id=?", (uid(),)).fetchall():
            if fremd(z["bestell_id"]):
                continue
            liste.append({"art": "abgleich_fehler", "name": AUFGABEN_ARTEN["abgleich_fehler"], "titel": f"{z['bestellnummer'] or 'gelöschter Auftrag'}: {z['letzter_fehler']}", "seit": z["angefordert_am"],
                          "ziel": "/admin/produktion?fehler=1"})
        grenze = (datetime.now() - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
        for z in con.execute("SELECT w.id, w.bestellung_id, k.bestellnummer, w.entschieden_am FROM kb_aenderungswuensche w JOIN kb_bestellungen k ON k.id=w.bestellung_id "
                             "WHERE w.status='in_arbeit' AND w.entschieden_am<? AND k.unternehmen_id=?", (grenze, uid())).fetchall():
            liste.append({"art": "wunsch_haengt", "name": AUFGABEN_ARTEN["wunsch_haengt"], "titel": z["bestellnummer"], "seit": z["entschieden_am"], "ziel": f"/admin/auftrag?id={z['bestellung_id']}#aenderungen"})
        if con.execute("SELECT name FROM sqlite_master WHERE name='shop_bestellungen'").fetchone():
            for z in con.execute("SELECT bestellnummer, erstellt_am FROM shop_bestellungen WHERE unternehmen_id=? AND uebergabe!='uebergeben' ORDER BY id", (uid(),)).fetchall():
                liste.append({"art": "uebergabe", "name": AUFGABEN_ARTEN["uebergabe"], "titel": z["bestellnummer"], "seit": z["erstellt_am"] or "", "ziel": "/admin/shop/bestellungen"})
        return liste
    finally:
        con.close()


def neue_bestellung_erledigen(bestell_id, wer, art="abgelegt"):
    """art: gedruckt | abgelegt. -> True, wenn der Auftrag bis eben neu war. Aufrufer prüft, dass das Konto ihn sehen darf."""
    con = _con()
    try:
        with dbk.transaktion(con):
            n = con.execute("UPDATE auf_aufgaben SET erledigt_am=?, erledigt_von=? WHERE art='neue_bestellung' AND bezug_id=? AND unternehmen_id=? AND erledigt_am IS NULL",
                            (zeitstempel(), wer, bestell_id, uid())).rowcount
            if n:
                verlauf_schreiben(bestell_id, art, wer, con=con)
        return bool(n)
    finally:
        con.close()

