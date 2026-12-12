"""AP09: Inventur – Festschreiben, Prüfung vor dem Abschluss, Gebinde und lose Menge.

Die Zähl- und Anzeigeseiten bleiben in ``app.py`` (Bestand). Hier liegt, was neu ist und sich testen lässt:

* ``struktur``: neue Spalten und der Schreibschutz für festgeschriebene Inventuren (additiv, mehrfach ausführbar).
* ``pruefung``: was vor dem Abschluss noch offen ist (nicht gezählt, ohne Preis, Standort nicht fertig gemeldet).
* ``einfrieren``: schreibt Menge, Einkaufspreis, Bewertungsgrundlage und Wert dauerhaft in die Inventur.
* ``menge_aus``: Gebinde und lose Menge zu einer Menge in Gebinden zusammenrechnen.

Ältere, schon abgeschlossene Inventuren haben keinen Festschreibungszeitpunkt und bleiben genau wie sie waren.
"""
from decimal import Decimal

import datenbank as dbk
import stammdaten as stam

POSTEN_SPALTEN = {
    "preis_quelle": "TEXT",        # manuell | sortiment | fehlt
    "preis_stand": "TEXT",         # Stand des Einkaufspreises (Datum)
    "inhalt_menge": "REAL",        # Inhalt eines Gebindes zum Zeitpunkt des Festschreibens
    "inhalt_einheit": "TEXT",
    "gebinde_ganz": "REAL",        # ganze Gebinde (Eingabe)
    "lose_menge": "REAL",          # lose Menge in der Inhaltseinheit (Eingabe)
    "wert": "REAL",                # Menge × Einkaufspreis, nur bei festgeschriebenen Inventuren
    "bewertung_hinweis": "TEXT",   # leer = bewertet; sonst Schlüssel aus HINWEISE (Wert fehlt, Bewertung unvollständig)
}
INVENTUR_SPALTEN = {
    "eingefroren_am": "TEXT",
    "eingefroren_von": "TEXT",
    "summe_wert": "REAL",
    "wert_luecken": "INTEGER",     # Anzahl gezählter Artikel ohne verwertbaren Preis (Bewertung unvollständig)
}

HINWEISE = {
    "kein_preis": "Kein aktueller Einkaufspreis hinterlegt",
    "quelle_inaktiv": "Keine aktive Bezugsquelle mit Preis (Quelle deaktiviert)",
    "preis_je_einheit": "Nur ein Preis je kg/l/Stück festgelegt – Preis je Gebinde unbekannt",
    "gebinde_geaendert": "Die Gebindegröße wurde nach dem Zählen geändert",
    "einheit_geaendert": "Die Mengeneinheit des Gebindes wurde nach dem Zählen geändert",
    "artikel_fehlt": "Artikel nicht mehr vorhanden",
}


class InvFehler(Exception):
    pass


def struktur(con):
    for spalte, typ in POSTEN_SPALTEN.items():
        dbk.spalte_ergaenzen(con, "inventur_posten", spalte, typ)
    for spalte, typ in INVENTUR_SPALTEN.items():
        dbk.spalte_ergaenzen(con, "inventuren", spalte, typ)
    sperre = "(SELECT COALESCE(eingefroren_am, '') FROM inventuren WHERE id={}) != ''"
    meldung = "RAISE(ABORT, 'Inventur ist abgeschlossen und festgeschrieben')"
    for name, ereignis, bezug in (("upd", "UPDATE", "OLD.inventur_id"), ("del", "DELETE", "OLD.inventur_id"), ("ins", "INSERT", "NEW.inventur_id")):
        con.execute(f"CREATE TRIGGER IF NOT EXISTS trg_inv_posten_{name} BEFORE {ereignis} ON inventur_posten "
                    f"WHEN {sperre.format(bezug)} BEGIN SELECT {meldung}; END")
    for name, ereignis, bezug in (("upd", "UPDATE", "OLD.inventur_id"), ("del", "DELETE", "OLD.inventur_id"), ("ins", "INSERT", "NEW.inventur_id")):
        con.execute(f"CREATE TRIGGER IF NOT EXISTS trg_inv_meld_{name} BEFORE {ereignis} ON inventur_meldungen "
                    f"WHEN {sperre.format(bezug)} BEGIN SELECT {meldung}; END")
    con.execute("CREATE TRIGGER IF NOT EXISTS trg_inventuren_upd BEFORE UPDATE ON inventuren "
                "WHEN COALESCE(OLD.eingefroren_am, '') != '' AND (NEW.status != OLD.status OR COALESCE(NEW.eingefroren_am, '') != OLD.eingefroren_am "
                "OR NEW.standorte != OLD.standorte OR NEW.stichtag != OLD.stichtag OR COALESCE(NEW.summe_wert, -1) != COALESCE(OLD.summe_wert, -1)) "
                f"BEGIN SELECT {meldung}; END")
    # Nachbesserung: Zeilen dürfen auch nicht durch Umhängen in eine festgeschriebene Inventur hineinkommen,
    # und an einer festgeschriebenen Inventur ändert sich nichts mehr (auch nicht Titel, Notiz, Unternehmen).
    con.execute("CREATE TRIGGER IF NOT EXISTS trg_inv_posten_umhaengen BEFORE UPDATE OF inventur_id ON inventur_posten "
                f"WHEN NEW.inventur_id != OLD.inventur_id AND {sperre.format('NEW.inventur_id')} BEGIN SELECT {meldung}; END")
    con.execute("CREATE TRIGGER IF NOT EXISTS trg_inv_meld_umhaengen BEFORE UPDATE OF inventur_id ON inventur_meldungen "
                f"WHEN NEW.inventur_id != OLD.inventur_id AND {sperre.format('NEW.inventur_id')} BEGIN SELECT {meldung}; END")
    con.execute("CREATE TRIGGER IF NOT EXISTS trg_inventuren_upd_alles BEFORE UPDATE ON inventuren "
                f"WHEN COALESCE(OLD.eingefroren_am, '') != '' BEGIN SELECT {meldung}; END")
    con.execute("CREATE TRIGGER IF NOT EXISTS trg_inventuren_del BEFORE DELETE ON inventuren "
                f"WHEN COALESCE(OLD.eingefroren_am, '') != '' BEGIN SELECT {meldung}; END")


def init(db_pfad):
    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            struktur(con)
    finally:
        con.close()


def ist_festgeschrieben(inventur):
    try:
        return bool((inventur["eingefroren_am"] or "").strip())
    except (KeyError, IndexError, TypeError):
        return False


def menge_aus(gebinde_ganz, lose, inhalt_menge):
    """Menge in Gebinden = ganze Gebinde + lose Menge / Inhalt eines Gebindes.

    Ohne bekannten Inhalt ist eine lose Menge nicht umrechenbar: dann Fehler statt Raten.
    """
    ganz = Decimal(str(gebinde_ganz or 0))
    if lose in (None, "", 0, Decimal(0)):
        return float(ganz)
    if not inhalt_menge or float(inhalt_menge) <= 0:
        raise InvFehler("Für diesen Artikel ist der Inhalt eines Gebindes nicht hinterlegt – lose Mengen lassen sich nicht umrechnen. "
                        "Bitte in Gebinden zählen (z. B. 0,5).")
    rest = Decimal(str(lose)) / Decimal(str(inhalt_menge))
    return float(ganz + rest)


def _fest(row, spalte):
    try:
        return row[spalte]
    except (KeyError, IndexError):
        return None


def _gleich(a, b):
    if a is None or b is None:
        return True            # nichts zum Vergleichen (ältere Zeile): kein Befund
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return str(a).strip().lower() == str(b).strip().lower()


def produktpreis(con, uid, product_id):
    """Der heute gültige Einkaufspreis je Gebinde aus dem Sortiment -> (preis, stand, hinweis, uebernommen).

    ``hinweis`` leer: verwendbar. Sonst steht dort, warum kein Preis verwendet werden darf. Ein früher gespeicherter
    oder in der Inventur kopierter Preis wird nie als Ersatz genommen.
    """
    pr = con.execute("SELECT * FROM products WHERE id=? AND unternehmen_id=?", (product_id, uid)).fetchone() if product_id is not None else None
    if pr is None:
        return None, "", "artikel_fehlt", False
    if pr["einkaufspreis"] is None or (_fest(pr, "kalk_status") or "ok") == "fehlt":
        return None, "", "kein_preis", False
    methode = _fest(pr, "kalk_methode") or "bevorzugt"
    if methode == "manuell":
        return None, "", "preis_je_einheit", False
    if methode in ("bevorzugt", "guenstigster"):
        quellen = con.execute("SELECT id, aktiv FROM produkt_haendler WHERE product_id=? AND unternehmen_id=? AND aktiv=1 AND einkaufspreis IS NOT NULL",
                              (product_id, uid)).fetchall()
        bev = _fest(pr, "bevorzugt_bezug_id")
        if not quellen or (methode == "bevorzugt" and bev and not any(q["id"] == bev for q in quellen)):
            return None, "", "quelle_inaktiv", False
    return float(pr["einkaufspreis"]), pr["preis_stand"] or "", "", methode == "uebernommen"


def bewerten(con, uid, posten):
    """Bewertung eines gezählten Postens -> dict(preis, quelle, stand, hinweis, wert, inhalt_menge, inhalt_einheit).

    Reihenfolge: von Hand festgelegter Preis, sonst der heute gültige Sortimentspreis, sonst ‚fehlt‘. Hat sich nach dem Zählen
    die Gebindegröße oder -einheit geändert, passt der Preis nicht mehr zur gezählten Menge: kein Wert, klarer Hinweis.
    """
    produkt = con.execute("SELECT inhalt_menge, inhalt_einheit, package_size FROM products WHERE id=? AND unternehmen_id=?",
                          (posten["product_id"], uid)).fetchone() if posten["product_id"] is not None else None
    cur_menge = produkt["inhalt_menge"] if produkt else None
    cur_einheit = produkt["inhalt_einheit"] if produkt else None
    erg = {"preis": None, "quelle": "fehlt", "stand": "", "hinweis": "", "wert": None,
           "inhalt_menge": _fest(posten, "inhalt_menge") if _fest(posten, "inhalt_menge") is not None else cur_menge,
           "inhalt_einheit": _fest(posten, "inhalt_einheit") if _fest(posten, "inhalt_einheit") is not None else cur_einheit}
    menge = posten["menge"] or 0
    if posten["preis_manuell"] and posten["einkaufspreis"] is not None:
        erg.update(preis=float(posten["einkaufspreis"]), quelle="manuell")
    else:
        preis, stand, hinweis, _uebernommen = produktpreis(con, uid, posten["product_id"])
        if hinweis:
            erg["hinweis"] = hinweis
        else:
            gezaehlt_einheit = _fest(posten, "inhalt_einheit")
            if not _gleich(_fest(posten, "inhalt_menge"), cur_menge) and cur_menge is not None:
                erg["hinweis"] = "gebinde_geaendert"
            elif gezaehlt_einheit and cur_einheit and str(gezaehlt_einheit).strip().lower() != str(cur_einheit).strip().lower():
                erg["hinweis"] = "einheit_geaendert"
            else:
                erg.update(preis=preis, quelle="sortiment", stand=stand)
    if erg["preis"] is not None:
        erg["wert"] = float((Decimal(str(menge)) * Decimal(str(erg["preis"]))).quantize(Decimal("0.0001")))
    if menge <= 0:
        erg["hinweis"] = ""        # nichts gezählt: keine Bewertung nötig
        erg["wert"] = 0.0 if erg["preis"] is not None else None
    return erg


def preisgrundlage(posten, produkt):
    """Kurzfassung für ältere Aufrufer -> (preis, quelle, stand); verwendet nie einen veralteten Preis."""
    if posten["preis_manuell"] and posten["einkaufspreis"] is not None:
        return float(posten["einkaufspreis"]), "manuell", ""
    if produkt is not None and produkt["einkaufspreis"] is not None:
        return float(produkt["einkaufspreis"]), "sortiment", produkt["preis_stand"] or ""
    return None, "fehlt", ""


def pruefung(con, uid, inventur, sortiment_von):
    """Was ist vor dem Abschluss noch offen?

    ``sortiment_von(location_id)`` liefert die Artikel, die der Standort zählen soll (Aufruf aus ``app.py``).
    ``ohne_preis`` enthält alle gezählten Artikel, die sich nicht bewerten lassen (mit Begründung in ``luecken``).
    """
    iid = inventur["id"]
    standorte = [s for s in (inventur["standorte"] or "").split(",") if s]
    ergebnis = {"standorte": {}, "ohne_preis": [], "luecken": [], "nicht_gezaehlt": 0, "nicht_fertig": [], "probleme": 0, "kennung": ""}
    meldungen = {m["location_id"] for m in con.execute("SELECT location_id FROM inventur_meldungen WHERE inventur_id=? AND unternehmen_id=?", (iid, uid))}
    for lid in standorte:
        sortiment = list(sortiment_von(lid))
        posten = con.execute("SELECT * FROM inventur_posten WHERE inventur_id=? AND location_id=? AND unternehmen_id=?", (iid, lid, uid)).fetchall()
        gezaehlt_ids = {p["product_id"] for p in posten if p["product_id"] is not None}
        fehlt = [p["name"] for p in sortiment if p["id"] not in gezaehlt_ids]
        ohne, gruende = [], []
        for p in posten:
            if (p["menge"] or 0) <= 0:
                continue
            b = bewerten(con, uid, p)
            if b["wert"] is None:
                ohne.append(p["name"])
                gruende.append((p["name"], b["hinweis"] or "kein_preis"))
        ergebnis["standorte"][lid] = {"sortiment": len(sortiment), "gezaehlt": len(gezaehlt_ids), "nicht_gezaehlt": fehlt, "ohne_preis": ohne,
                                      "luecken": gruende, "fertig_gemeldet": lid in meldungen}
        ergebnis["nicht_gezaehlt"] += len(fehlt)
        ergebnis["ohne_preis"].extend((lid, n) for n in ohne)
        ergebnis["luecken"].extend((lid, n, g) for n, g in gruende)
        if lid not in meldungen:
            ergebnis["nicht_fertig"].append(lid)
    ergebnis["probleme"] = (ergebnis["nicht_gezaehlt"] > 0) + (len(ergebnis["ohne_preis"]) > 0) + (len(ergebnis["nicht_fertig"]) > 0)
    import hashlib
    roh = repr((sorted(ergebnis["nicht_fertig"]), ergebnis["nicht_gezaehlt"], sorted(ergebnis["luecken"])))
    ergebnis["kennung"] = hashlib.sha256(roh.encode()).hexdigest()[:16]
    return ergebnis


def einfrieren(con, uid, inventur_id, benutzer, zeit, sortiment_von=None, befund_kennung=None):
    """Schreibt Menge, Preis, Bewertungsgrundlage und Wert unveränderlich fest und sperrt die Inventur.

    Läuft in der Transaktion des Aufrufers (nach dem Sperren der Datenbank, also ohne gleichzeitige Eingaben).
    Gibt es offene Punkte und stimmt ``befund_kennung`` nicht mit dem Stand unter der Sperre überein, wird nicht abgeschlossen:
    zwischen Prüfseite und Abschluss hat sich dann etwas geändert. Ein Artikel ohne verwertbaren Preis bekommt keinen Wert
    (nie einen alten Preis), die Inventur wird als ‚Bewertung unvollständig‘ (``wert_luecken``) gekennzeichnet.
    """
    inv = con.execute("SELECT * FROM inventuren WHERE id=? AND unternehmen_id=?", (inventur_id, uid)).fetchone()
    if not inv:
        raise InvFehler("Inventur nicht gefunden.")
    if ist_festgeschrieben(inv) or inv["status"] == "abgeschlossen":
        raise InvFehler("Diese Inventur ist schon abgeschlossen.")
    if sortiment_von is not None and befund_kennung is not None:
        befund = pruefung(con, uid, inv, sortiment_von)
        if befund["probleme"] and befund["kennung"] != befund_kennung:
            raise InvFehler("Seit der Prüfung hat sich etwas geändert (Zählung, Preise oder Meldung). Bitte die Prüfung noch einmal ansehen.")
    summe = Decimal(0)
    luecken = 0
    for p in con.execute("SELECT * FROM inventur_posten WHERE inventur_id=? AND unternehmen_id=?", (inventur_id, uid)).fetchall():
        b = bewerten(con, uid, p)
        if (p["menge"] or 0) > 0 and b["wert"] is None:
            luecken += 1
        con.execute("UPDATE inventur_posten SET einkaufspreis=?, preis_quelle=?, preis_stand=?, inhalt_menge=?, inhalt_einheit=?, wert=?, bewertung_hinweis=? WHERE id=?",
                    (b["preis"], b["quelle"], b["stand"], b["inhalt_menge"], b["inhalt_einheit"], b["wert"], b["hinweis"], p["id"]))
        if b["wert"] is not None and (p["menge"] or 0) > 0:
            summe += Decimal(str(b["wert"]))
    con.execute("UPDATE inventuren SET status='abgeschlossen', abgeschlossen=?, eingefroren_am=?, eingefroren_von=?, summe_wert=?, wert_luecken=? WHERE id=? AND unternehmen_id=?",
                (zeit, zeit, benutzer or "", float(summe), luecken, inventur_id, uid))
    return float(summe)


def grundlage_text(p):
    """Verständliche Bewertungsgrundlage einer Zeile (für Anzeige, Druck und CSV)."""
    try:
        quelle = p["preis_quelle"]
    except (KeyError, IndexError):
        quelle = None
    if quelle == "manuell":
        return "von Hand eingetragen"
    if quelle == "sortiment":
        try:
            stand = p["preis_stand"]
        except (KeyError, IndexError):
            stand = ""
        return "Einkaufspreis Sortiment" + (f" (Stand {stand[8:10]}.{stand[5:7]}.{stand[:4]})" if stand and len(stand) >= 10 else "")
    if quelle == "fehlt":
        try:
            h = p["bewertung_hinweis"]
        except (KeyError, IndexError):
            h = ""
        return "nicht bewertet: " + HINWEISE.get(h or "kein_preis", "kein Preis hinterlegt")
    return "Einkaufspreis laut Inventur" if p["einkaufspreis"] is not None else "kein Preis hinterlegt"
