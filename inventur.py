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
}
INVENTUR_SPALTEN = {
    "eingefroren_am": "TEXT",
    "eingefroren_von": "TEXT",
    "summe_wert": "REAL",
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


def preisgrundlage(posten, produkt):
    """-> (preis, quelle, stand). Ein von Hand eingetragener Preis gewinnt, dann der Preis aus dem Sortiment, sonst ‚fehlt‘."""
    if posten["preis_manuell"] and posten["einkaufspreis"] is not None:
        return float(posten["einkaufspreis"]), "manuell", ""
    if produkt is not None and produkt["einkaufspreis"] is not None:
        return float(produkt["einkaufspreis"]), "sortiment", produkt["preis_stand"] or ""
    if posten["einkaufspreis"] is not None:       # ältere Inventur ohne Sortimentspreis
        return float(posten["einkaufspreis"]), "sortiment", ""
    return None, "fehlt", ""


def pruefung(con, uid, inventur, sortiment_von):
    """Was ist vor dem Abschluss noch offen?

    ``sortiment_von(location_id)`` liefert die Artikel, die der Standort zählen soll (Aufruf aus ``app.py``).
    """
    iid = inventur["id"]
    standorte = [s for s in (inventur["standorte"] or "").split(",") if s]
    ergebnis = {"standorte": {}, "ohne_preis": [], "nicht_gezaehlt": 0, "nicht_fertig": [], "probleme": 0}
    meldungen = {m["location_id"] for m in con.execute("SELECT location_id FROM inventur_meldungen WHERE inventur_id=? AND unternehmen_id=?", (iid, uid))}
    for lid in standorte:
        sortiment = list(sortiment_von(lid))
        posten = con.execute("SELECT ip.*, p.einkaufspreis AS sortiment_preis FROM inventur_posten ip "
                             "LEFT JOIN products p ON p.id=ip.product_id AND p.unternehmen_id=ip.unternehmen_id "
                             "WHERE ip.inventur_id=? AND ip.location_id=? AND ip.unternehmen_id=?", (iid, lid, uid)).fetchall()
        gezaehlt_ids = {p["product_id"] for p in posten if p["product_id"] is not None}
        fehlt = [p["name"] for p in sortiment if p["id"] not in gezaehlt_ids]
        ohne = []
        for p in posten:
            if (p["menge"] or 0) <= 0:
                continue
            preis = p["einkaufspreis"] if p["preis_manuell"] else (p["sortiment_preis"] if p["sortiment_preis"] is not None else p["einkaufspreis"])
            if preis is None:
                ohne.append(p["name"])
        ergebnis["standorte"][lid] = {"sortiment": len(sortiment), "gezaehlt": len(gezaehlt_ids), "nicht_gezaehlt": fehlt, "ohne_preis": ohne,
                                      "fertig_gemeldet": lid in meldungen}
        ergebnis["nicht_gezaehlt"] += len(fehlt)
        ergebnis["ohne_preis"].extend((lid, n) for n in ohne)
        if lid not in meldungen:
            ergebnis["nicht_fertig"].append(lid)
    ergebnis["probleme"] = (ergebnis["nicht_gezaehlt"] > 0) + (len(ergebnis["ohne_preis"]) > 0) + (len(ergebnis["nicht_fertig"]) > 0)
    return ergebnis


def einfrieren(con, uid, inventur_id, benutzer, zeit):
    """Schreibt Menge, Preis, Bewertungsgrundlage und Wert unveränderlich fest und sperrt die Inventur.

    Läuft in der Transaktion des Aufrufers. Wirft ``InvFehler``, wenn die Inventur nicht offen ist.
    """
    inv = con.execute("SELECT * FROM inventuren WHERE id=? AND unternehmen_id=?", (inventur_id, uid)).fetchone()
    if not inv:
        raise InvFehler("Inventur nicht gefunden.")
    if ist_festgeschrieben(inv) or inv["status"] == "abgeschlossen":
        raise InvFehler("Diese Inventur ist schon abgeschlossen.")
    summe = Decimal(0)
    for p in con.execute("SELECT * FROM inventur_posten WHERE inventur_id=? AND unternehmen_id=?", (inventur_id, uid)).fetchall():
        produkt = (con.execute("SELECT einkaufspreis, preis_stand, inhalt_menge, inhalt_einheit FROM products WHERE id=? AND unternehmen_id=?",
                               (p["product_id"], uid)).fetchone() if p["product_id"] is not None else None)
        preis, quelle, stand = preisgrundlage(p, produkt)
        wert = (float((Decimal(str(p["menge"] or 0)) * Decimal(str(preis))).quantize(Decimal("0.0001"))) if preis is not None else None)
        con.execute("UPDATE inventur_posten SET einkaufspreis=?, preis_quelle=?, preis_stand=?, inhalt_menge=?, inhalt_einheit=?, wert=? WHERE id=?",
                    (preis, quelle, stand, produkt["inhalt_menge"] if produkt else None, produkt["inhalt_einheit"] if produkt else None, wert, p["id"]))
        if wert is not None and (p["menge"] or 0) > 0:
            summe += Decimal(str(wert))
    con.execute("UPDATE inventuren SET status='abgeschlossen', abgeschlossen=?, eingefroren_am=?, eingefroren_von=?, summe_wert=? WHERE id=? AND unternehmen_id=?",
                (zeit, zeit, benutzer or "", float(summe), inventur_id, uid))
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
        return "kein Preis hinterlegt"
    return "Einkaufspreis laut Inventur" if p["einkaufspreis"] is not None else "kein Preis hinterlegt"
