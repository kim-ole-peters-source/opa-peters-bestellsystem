#!/usr/bin/env python3
"""AP05 – Internes Warenbestellsystem: Rechenlogik ohne Seiten.

Hier steht, was nicht an einer Webseite hängt:

* Struktur-Ergänzungen (nur additiv, mehrfach ausführbar)
* persönliche Mitarbeiter-PIN
* Tagesmarkierung („heute schon bestellt“) nach Berliner Kalendertag
* doppelte Bestellungen verhindern (Vorgangsnummer + Inhaltsabgleich)
* Bestellung anlegen (Schnappschuss von Quelle und Gebindegröße)
* Zusammenfassen mit Umrechnung der Gebindegrößen (AP04)
* Quelle einer Bestellposition bewusst ändern
* Einkaufslisten mit Kostenschätzung

Die Seiten stehen in ``verwaltung_bestellungen.py``, der Formularablauf des
Standorts in ``app.py``.

Grundsätze
* Alles gehört zu einem Unternehmen (``unternehmen_id``) – jede Abfrage filtert.
* Einkaufspreise gelangen nur in Funktionen, die ausdrücklich ``mit_preisen``
  verlangen. Die Standortseiten rufen keine davon auf.
* Eine fehlende Angabe wird nie zu 0 € oder 0 Stück.
"""

import hashlib
import hmac
import json
import re
import uuid
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_CEILING
from zoneinfo import ZoneInfo

import datenbank as dbk
import stammdaten as stam

BERLIN = ZoneInfo("Europe/Berlin")
H = {}

# Wie lange derselbe Warenkorb (gleicher Standort, gleiche Positionen) als
# versehentliche Wiederholung gilt, wenn keine Vorgangsnummer mitkommt oder die
# Vorgangsnummer neu ist (z. B. zweites Gerät, Wiederholung nach Verbindungsabbruch).
DOPPEL_FENSTER_SEKUNDEN = 120

PIN_MIN, PIN_MAX = 4, 6
VORGANG_MUSTER = re.compile(r"^[0-9a-f]{32}$")


def init(helfer):
    H.update(helfer)


# --------------------------------------------------------------- Zeit (Berlin)

def jetzt():
    """Aktuelle Berliner Zeit. Tests dürfen ``H['jetzt']`` überschreiben."""
    if H.get("jetzt"):
        return H["jetzt"]()
    return datetime.now(BERLIN)


def berliner_tag(zeitpunkt):
    """Betrieblicher Kalendertag (ISO) für einen beliebigen Zeitpunkt, in Europe/Berlin.

    Ein Zeitpunkt ohne Zeitzone gilt als Berliner Ortszeit. Mit Zeitzone wird
    umgerechnet – so zählt 23:30 UTC im Sommer schon zum nächsten Berliner Tag.
    """
    if zeitpunkt.tzinfo is None:
        zeitpunkt = zeitpunkt.replace(tzinfo=BERLIN)
    return zeitpunkt.astimezone(BERLIN).date().isoformat()


def heute():
    return berliner_tag(jetzt())


def tag_text(tag):
    try:
        return datetime.strptime(tag, "%Y-%m-%d").strftime("%d.%m.%Y")
    except (TypeError, ValueError):
        return tag or ""


def _alt_zeit(text):
    """Das alte Textformat ``dd.mm.YYYY HH:MM`` (Berliner Ortszeit) -> datetime oder None."""
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(str(text or "").strip(), fmt)
        except ValueError:
            continue
    return None


# ------------------------------------------------------------------- Struktur

def struktur(con):
    """Ergänzt Spalten und Indizes. Nur additiv, beliebig oft ausführbar."""
    for tabelle, spalte, definition in (
        ("orders", "vorgang_id", "TEXT"),
        ("orders", "tag", "TEXT"),
        ("orders", "bestellt_am", "TEXT"),
        ("orders", "inhalt_pruefsumme", "TEXT"),
        ("orders", "bewusst_wiederholt", "INTEGER NOT NULL DEFAULT 0"),
        ("order_items", "lieferant_id", "INTEGER"),
        ("order_items", "bezug_id", "INTEGER"),
        ("order_items", "inhalt_menge", "TEXT"),
        ("order_items", "inhalt_einheit", "TEXT"),
        ("order_items", "quelle_urspruenglich", "TEXT"),
        ("order_items", "quelle_geaendert_am", "TEXT"),
        ("order_items", "quelle_geaendert_von", "TEXT"),
    ):
        dbk.spalte_ergaenzen(con, tabelle, spalte, definition)
    # Warenkorb-Zwischenspeicher: einmalige Übernahme aus der alten Tabelle (die bleibt für das Rückrollen bestehen)
    con.execute("CREATE TABLE IF NOT EXISTS ap05_marken (name TEXT PRIMARY KEY, gesetzt TEXT)")
    if (not con.execute("SELECT 1 FROM ap05_marken WHERE name='cart_drafts_uebernommen'").fetchone()
            and any(r[1] == "unternehmen_id" for r in con.execute("PRAGMA table_info(cart_drafts)"))):
        # nur ein einziges Mal (sonst würde ein geleerter Warenkorb nach einem Neustart wieder auftauchen)
        con.execute("INSERT OR IGNORE INTO cart_drafts_v2 (unternehmen_id, location_id, cart_json, updated_at, revision) "
                    "SELECT COALESCE(unternehmen_id, 1), location_id, cart_json, updated_at, 1 FROM cart_drafts")
        con.execute("INSERT OR IGNORE INTO ap05_marken (name, gesetzt) VALUES ('cart_drafts_uebernommen', ?)", (jetzt().isoformat(timespec="seconds"),))
    # Eine Vorgangsnummer gehört genau zu einer Bestellung (je Unternehmen).
    con.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_vorgang ON orders(unternehmen_id, vorgang_id) "
        "WHERE vorgang_id IS NOT NULL"
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_orders_tag ON orders(unternehmen_id, tag)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_orders_ort_tag ON orders(unternehmen_id, location, tag)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_orders_offen ON orders(unternehmen_id, completed_at)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_oi_order ON order_items(order_id)")
    con.execute("CREATE INDEX IF NOT EXISTS idx_oi_produkt ON order_items(product_id)")


def tage_nachtragen(con):
    """Setzt für ältere Bestellungen den Berliner Kalendertag. Verändert keine vorhandene Angabe."""
    zeilen = con.execute("SELECT id, created_at FROM orders WHERE tag IS NULL").fetchall()
    if not zeilen:
        return 0
    neu = []
    for z in zeilen:
        dt = _alt_zeit(z["created_at"])
        if dt:
            neu.append((dt.date().isoformat(), dt.isoformat(timespec="seconds"), z["id"]))
    with dbk.transaktion(con):
        con.executemany("UPDATE orders SET tag=?, bestellt_am=? WHERE id=? AND tag IS NULL", neu)
    return len(neu)


def starten(db_pfad):
    """Beim Programmstart. Mehrfach ausführbar."""
    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            struktur(con)
        return tage_nachtragen(con)
    finally:
        con.close()


# ---------------------------------------------------------------- Mitarbeiter-PIN
# Die Zuordnung PIN -> Person muss ohne Namenseingabe gehen („Bestellen per PIN“).
# Deshalb ein schlüsselgesicherter Hash (HMAC mit dem Programmgeheimnis) statt eines
# gesalzenen je Person: Die Prüfung kostet einen Rechenschritt, nicht einen je Person.
# Die eigentliche Absicherung gegen Raten ist die Bremse nach Fehlversuchen.

def _hash(pin):
    schluessel = hashlib.sha256(("opa-peters-mitarbeiter-pin|" + str(H["geheimnis"])).encode()).digest()
    return hmac.new(schluessel, str(pin).encode("utf-8"), hashlib.sha256).hexdigest()


def _pruefwert():
    """Kontrollwert des aktuellen Programmgeheimnisses (APP_SECRET). Verrät weder Geheimnis noch PINs."""
    return _hash("__pruefung__")


def _lesbar_fernet():
    """Schlüssel zum Verschlüsseln der PIN für die spätere Anzeige – abgeleitet aus dem Programmgeheimnis (APP_SECRET).
    Ändert sich APP_SECRET, sind PIN-Prüfwerte und lesbare PINs gemeinsam ungültig (wie schon bisher dokumentiert)."""
    import base64
    from cryptography.fernet import Fernet
    roh = hashlib.sha256(("opa-peters-mitarbeiter-pin-lesbar|" + str(H["geheimnis"])).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(roh))


def pin_regel(pin):
    """Leerer Text, wenn die PIN zulässig ist, sonst die Begründung."""
    pin = str(pin or "")
    if not pin.isdigit() or not (PIN_MIN <= len(pin) <= PIN_MAX):
        return f"Die PIN besteht aus {PIN_MIN} bis {PIN_MAX} Ziffern."
    if len(set(pin)) == 1:
        return "Diese PIN ist zu einfach (alle Ziffern gleich)."
    if pin in "01234567890123456789" or pin in "98765432109876543210":
        return "Diese PIN ist zu einfach (Zahlenreihe)."
    return ""


def pins_lesen():
    """{Personenkennung: {hash, gesetzt}} – die PINs hängen an der dauerhaften Kennung, nicht am Namen."""
    return dict(H["load_settings"]().get("mitarbeiter_pins") or {})


def pin_status():
    """{Personenkennung: Datum der Vergabe} – ohne die Hashes."""
    return {k: (v.get("gesetzt") or "") for k, v in pins_lesen().items() if isinstance(v, dict)}


def pins_lesbar():
    """Kennungen der Personen, deren PIN zur Anzeige hinterlegt ist (ältere PINs nicht: dort gibt es nur den Prüfwert)."""
    return {k for k, v in pins_lesen().items() if isinstance(v, dict) and v.get("lesbar")}


def pin_lesen(mitarbeiter_id):
    """Die PIN einer Person im Klartext, nur für die Verwaltung. -> (PIN, Fehlertext)."""
    eintrag = pins_lesen().get(mitarbeiter_id)
    if not isinstance(eintrag, dict) or not eintrag.get("hash"):
        return "", "Für diese Person gibt es keine PIN."
    if not schluessel_stimmt():
        return "", "Das Programmgeheimnis wurde geändert. Die PINs müssen neu vergeben werden."
    if not eintrag.get("lesbar"):
        return "", "Diese PIN wurde vor der Anzeige-Funktion vergeben und lässt sich nicht nachlesen. Bitte einmal neu vergeben, dann ist sie einsehbar."
    from cryptography.fernet import InvalidToken
    try:
        pin = _lesbar_fernet().decrypt(str(eintrag["lesbar"]).encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return "", "Die PIN ist nicht lesbar. Bitte neu vergeben."
    if not hmac.compare_digest(_hash(pin), eintrag.get("hash", "")):
        return "", "Die PIN ist nicht lesbar. Bitte neu vergeben."
    return pin, ""


def schluessel_stimmt():
    """False, wenn APP_SECRET seit der Vergabe der PINs gewechselt wurde: dann passt keine gespeicherte PIN mehr.
    Ohne PINs oder ohne Kontrollwert (noch nie vergeben) gibt es nichts zu prüfen."""
    einst = H["load_settings"]()
    if not einst.get("mitarbeiter_pins"):
        return True
    gespeichert = einst.get("mitarbeiter_pin_pruefwert")
    return (not gespeichert) or hmac.compare_digest(str(gespeichert), _pruefwert())


def pins_verwerfen(wer="System"):
    """Nach einem Wechsel von APP_SECRET: alle PINs löschen und den Kontrollwert erneuern. -> Anzahl gelöschter PINs."""
    einst = H["load_settings"]()
    anzahl = len(einst.get("mitarbeiter_pins") or {})
    einst["mitarbeiter_pins"] = {}
    einst["mitarbeiter_pin_pruefwert"] = _pruefwert()
    H["save_settings"](einst)
    H["sich"].protokollieren(wer, "Bestellungen", "PIN", f"{anzahl} Bestell-PINs verworfen (Programmgeheimnis geändert)",
                             unternehmen_id=H["unternehmen"](), quelle="AP05")
    return anzahl


def pflicht_aktiv():
    return bool(H["load_settings"]().get("bestell_pin_pflicht"))


def pflicht_aktivieren(wer="System"):
    """Beendet den Übergangsmodus endgültig (über die Oberfläche nicht umkehrbar). -> Fehlertext oder ''."""
    einst = H["load_settings"]()
    if einst.get("bestell_pin_pflicht"):
        return ""
    if not einst.get("mitarbeiter_pins"):
        return "Zuerst mindestens einer Person eine PIN geben."
    if not schluessel_stimmt():
        return "Die vorhandenen PINs passen nicht mehr zum Programmgeheimnis. Bitte zuerst neu vergeben."
    einst["bestell_pin_pflicht"] = jetzt().strftime("%Y-%m-%d")
    H["save_settings"](einst)
    H["sich"].protokollieren(wer, "Bestellungen", "PIN-Pflicht", "PIN-Pflicht aktiviert – Bestellen nur noch mit PIN",
                             unternehmen_id=H["unternehmen"](), quelle="AP05")
    return ""


def pin_setzen(mitarbeiter_id, pin):
    """Setzt die PIN einer aktiven Person (nach Kennung). -> Fehlertext oder ''."""
    person = H["mitarbeiter"].nach_id(mitarbeiter_id)
    if not person or not person.get("active", True):
        return "Diese Person gibt es nicht oder sie ist ausgeschieden."
    problem = pin_regel(pin)
    if problem:
        return problem
    if not schluessel_stimmt():
        return "Das Programmgeheimnis wurde geändert. Bitte erst alle alten PINs verwerfen, dann neu vergeben."
    einstellungen = H["load_settings"]()
    pins = dict(einstellungen.get("mitarbeiter_pins") or {})
    neu = _hash(pin)
    for schluessel, eintrag in pins.items():
        if schluessel != mitarbeiter_id and isinstance(eintrag, dict) and hmac.compare_digest(eintrag.get("hash", ""), neu):
            return "Diese PIN ist schon vergeben. Bitte eine andere wählen."
    pins[mitarbeiter_id] = {"hash": neu, "gesetzt": jetzt().strftime("%Y-%m-%d"),
                            "lesbar": _lesbar_fernet().encrypt(str(pin).encode("utf-8")).decode("ascii")}
    einstellungen["mitarbeiter_pins"] = pins
    einstellungen["mitarbeiter_pin_pruefwert"] = _pruefwert()
    H["save_settings"](einstellungen)
    return ""


def pin_loeschen(mitarbeiter_id):
    einstellungen = H["load_settings"]()
    pins = dict(einstellungen.get("mitarbeiter_pins") or {})
    if pins.pop(mitarbeiter_id, None) is not None:
        einstellungen["mitarbeiter_pins"] = pins
        H["save_settings"](einstellungen)
        return True
    return False


def pin_zuordnen(pin, standort_kennung):
    """Wer gehört zu dieser PIN? -> (Person {"id","name"} oder None, Fehlertext, Wartezeit in Sekunden).

    * Nur aktive Personen; die Zuordnung läuft über die dauerhafte Kennung, nie über den Namen.
    * Nach mehreren Fehlversuchen am selben Standort wird gebremst (wie bei der Anmeldung).
    * Die PIN selbst wird nirgends gespeichert oder protokolliert.
    """
    kennung = f"pin:{H['unternehmen']()}:{standort_kennung}"
    wartezeit = H["sich"].gebremst(kennung)
    if wartezeit:
        return None, f"Zu viele falsche PINs. Bitte in {wartezeit} Sekunden noch einmal versuchen.", wartezeit
    if not schluessel_stimmt():
        return None, "Die PINs müssen neu vergeben werden. Bitte die Verwaltung informieren.", 0
    pin = str(pin or "").strip()
    gefunden = None
    if pin.isdigit() and PIN_MIN <= len(pin) <= PIN_MAX:
        gesucht = _hash(pin)
        aktive = {p["id"]: p for p in H["mitarbeiter"].personen(nur_aktive=True)}
        for mid, eintrag in pins_lesen().items():
            if isinstance(eintrag, dict) and hmac.compare_digest(eintrag.get("hash", ""), gesucht) and mid in aktive:
                gefunden = {"id": mid, "name": aktive[mid]["name"]}
    H["sich"].versuch_merken(kennung, "mitarbeiter-pin", bool(gefunden))
    if not gefunden:
        return None, "Die PIN stimmt nicht. Bitte noch einmal eingeben.", 0
    return gefunden, "", 0


# ------------------------------------------------------------ Tagesmarkierung

def heute_bestellt(con, unternehmen_id, standort, tag=None, produkt_ids=None):
    """Was wurde an diesem Berliner Kalendertag für diesen Standort schon bestellt?

    -> {product_id: {"menge", "einheit", "zeit", "wer": [Namen], "bestellungen"}}
    Gezählt wird alles, was an dem Tag gesendet wurde – auch bereits abgehakte
    Bestellungen. Am nächsten Kalendertag beginnt die Markierung von vorn;
    der Verlauf bleibt vollständig.
    """
    tag = tag or heute()
    sql = (
        "SELECT oi.product_id, oi.quantity, oi.package_size, o.bestellt_am, o.created_at, o.ordered_by, o.id AS oid "
        "FROM order_items oi JOIN orders o ON o.id = oi.order_id "
        "WHERE o.unternehmen_id=? AND o.location=? AND o.tag=? AND oi.deleted_at IS NULL "
        "AND oi.product_id IS NOT NULL AND oi.quantity > 0"
    )
    params = [unternehmen_id, standort, tag]
    if produkt_ids is not None:
        ids = [int(i) for i in produkt_ids]
        if not ids:
            return {}
        sql += " AND oi.product_id IN (" + ",".join("?" for _ in ids) + ")"
        params += ids
    ergebnis = {}
    for z in con.execute(sql, params).fetchall():
        e = ergebnis.setdefault(z["product_id"], {"menge": 0, "einheit": z["package_size"] or "", "zeit": "",
                                                  "wer": [], "bestellungen": set()})
        e["menge"] += int(z["quantity"] or 0)
        zeit = (z["bestellt_am"] or "")[11:16] or (str(z["created_at"] or "")[11:16])
        if zeit > e["zeit"]:
            e["zeit"] = zeit
        if z["ordered_by"] and z["ordered_by"] not in e["wer"]:
            e["wer"].append(z["ordered_by"])
        e["bestellungen"].add(z["oid"])
    for e in ergebnis.values():
        e["bestellungen"] = len(e["bestellungen"])
    return ergebnis


def markierung_text(eintrag):
    """Kurzer Text für die grüne Markierung im Shop."""
    wer = ", ".join(eintrag["wer"])
    teile = [f"Heute schon bestellt: {eintrag['menge']} × {eintrag['einheit']}".strip()]
    if eintrag["zeit"]:
        teile.append(f"zuletzt {eintrag['zeit']} Uhr")
    if wer:
        teile.append(wer)
    return " · ".join(teile)


# --------------------------------------------------------- Doppelbestellungen

def inhalt_pruefsumme(standort, positionen):
    """Fingerabdruck eines Warenkorbs: gleicher Standort + gleiche Positionen = gleicher Wert."""
    teile = sorted(f"{p['product_id']}:{int(p['quantity'])}" for p in positionen)
    return hashlib.sha256((str(standort) + "|" + ",".join(teile)).encode("utf-8")).hexdigest()


def neue_vorgang_id():
    return uuid.uuid4().hex


def vorgang_gueltig(wert):
    return bool(VORGANG_MUSTER.match(str(wert or "")))


def bestellung_zu_vorgang(con, unternehmen_id, standort, vorgang_id):
    """Ist diese Vorgangsnummer schon verbraucht? -> Bestellung (Zeile) oder None."""
    if not vorgang_gueltig(vorgang_id):
        return None
    return con.execute(
        "SELECT id, order_number, location, ordered_by, pdf_filename, order_image_filename FROM orders "
        "WHERE unternehmen_id=? AND location=? AND vorgang_id=?", (unternehmen_id, standort, vorgang_id)).fetchone()


def kuerzlich_gleich(con, unternehmen_id, standort, pruefsumme, sekunden=None):
    """Gab es vor Kurzem schon genau diese Bestellung? (Zwei Geräte, Wiederholung nach Abbruch.)"""
    grenze = (jetzt() - timedelta(seconds=sekunden or DOPPEL_FENSTER_SEKUNDEN)).replace(tzinfo=None).isoformat(timespec="seconds")
    return con.execute(
        "SELECT id, order_number, pdf_filename, ordered_by FROM orders WHERE unternehmen_id=? AND location=? "
        "AND inhalt_pruefsumme=? AND bestellt_am >= ? AND bewusst_wiederholt=0 ORDER BY id DESC LIMIT 1",
        (unternehmen_id, standort, pruefsumme, grenze)).fetchone()


# ------------------------------------------------------------ Quelle / Schnappschuss

def aktive_zeilen(con, unternehmen_id, product_id):
    return con.execute(
        "SELECT z.*, l.name AS lieferant_name, l.art AS lieferant_art FROM produkt_haendler z "
        "LEFT JOIN stamm_lieferanten l ON l.id = z.lieferant_id "
        "WHERE z.unternehmen_id=? AND z.product_id=? AND z.aktiv=1 ORDER BY z.id",
        (unternehmen_id, product_id)).fetchall()


def standard_quelle(con, unternehmen_id, produkt):
    """Die Quelle, die ein Artikel von sich aus hat: die bevorzugte Bezugsquelle.

    -> {"name", "lieferant_id", "bezug_id", "inhalt_menge", "inhalt_einheit"}
    Ohne Bezugszeile bleibt der alte Text im Artikel (``products.source``) maßgeblich.
    """
    zeilen = aktive_zeilen(con, unternehmen_id, produkt["id"])
    wahl = None
    bevorzugt = produkt["bevorzugt_bezug_id"] if "bevorzugt_bezug_id" in produkt.keys() else None
    for z in zeilen:
        if bevorzugt and z["id"] == bevorzugt:
            wahl = z
    if wahl is None and zeilen:
        wahl = zeilen[0]
    name = (produkt["source"] or "").strip()
    lieferant_id = None
    bezug_id = None
    if wahl is not None:
        name = (wahl["lieferant_name"] or wahl["haendler"] or name).strip()
        lieferant_id = wahl["lieferant_id"]
        bezug_id = wahl["id"]
    elif name:
        z = con.execute("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=? AND schluessel=?",
                        (unternehmen_id, stam.schluessel(name))).fetchone()
        lieferant_id = z["id"] if z else None
    menge = produkt["inhalt_menge"] if "inhalt_menge" in produkt.keys() else None
    einheit = produkt["inhalt_einheit"] if "inhalt_einheit" in produkt.keys() else None
    if (menge is None or not einheit) and wahl is not None:
        menge, einheit = wahl["inhalt_menge"], wahl["inhalt_einheit"]
    return {"name": name or "Ohne Bezugsquelle", "lieferant_id": lieferant_id, "bezug_id": bezug_id,
            "inhalt_menge": None if menge is None else str(stam.dezimal(menge)),
            "inhalt_einheit": einheit or None}


def bestellung_anlegen(con, unternehmen_id, kopf, positionen):
    """Schreibt Bestellung und Positionen in EINER Transaktion.

    ``kopf``: order_number, location, ordered_by, buyer_group, note, pdf_filename, pdf_data,
    order_image_filename, vorgang_id, bewusst_wiederholt.
    Gibt (order_id, neu) zurück. ``neu`` ist False, wenn die Vorgangsnummer schon
    verbraucht war (zwei gleichzeitige Sendungen): dann wird die vorhandene
    Bestellung geliefert und nichts doppelt geschrieben.
    """
    zeit = jetzt()
    lokal = zeit.replace(tzinfo=None)
    pruefsumme = inhalt_pruefsumme(kopf["location"], positionen)
    with dbk.transaktion(con):
        vorhanden = bestellung_zu_vorgang(con, unternehmen_id, kopf["location"], kopf.get("vorgang_id"))
        if vorhanden is not None:
            return vorhanden["id"], False
        if not kopf.get("bewusst_wiederholt"):
            gleich = kuerzlich_gleich(con, unternehmen_id, kopf["location"], pruefsumme)
            if gleich is not None:
                return gleich["id"], False
        cur = con.execute(
            "INSERT INTO orders (order_number, location, ordered_by, buyer_group, note, pdf_filename, pdf_data, "
            "order_image_filename, created_at, unternehmen_id, vorgang_id, tag, bestellt_am, inhalt_pruefsumme, "
            "bewusst_wiederholt, mitarbeiter_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (kopf["order_number"], kopf["location"], kopf["ordered_by"], kopf.get("buyer_group"), kopf.get("note", ""),
             kopf["pdf_filename"], kopf.get("pdf_data"), kopf.get("order_image_filename"),
             lokal.strftime("%d.%m.%Y %H:%M"), unternehmen_id,
             kopf["vorgang_id"] if vorgang_gueltig(kopf.get("vorgang_id")) else None,
             berliner_tag(zeit), lokal.isoformat(timespec="seconds"), pruefsumme,
             1 if kopf.get("bewusst_wiederholt") else 0, kopf.get("mitarbeiter_id")))
        order_id = cur.lastrowid
        for p in positionen:
            con.execute(
                "INSERT INTO order_items (order_id, product_id, product_name, package_size, category, source, quantity, "
                "lieferant_id, bezug_id, inhalt_menge, inhalt_einheit, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (order_id, p["product_id"], p["product_name"], p["package_size"], p["category"], p["source"],
                 p["quantity"], p.get("lieferant_id"), p.get("bezug_id"), p.get("inhalt_menge"), p.get("inhalt_einheit"),
                 unternehmen_id))
    return order_id, True


# ---------------------------------------------------------------- Abfragen

def positionen_laden(con, unternehmen_id, von=None, bis=None, standort="", kategorie="", artikel="",
                     quelle="", nur_offene=False, tag=None, limit=None, offset=0):
    """Bestellpositionen mit Kopfdaten – gefiltert im Server (SQL), nie alles laden.

    ``von``/``bis``: Berliner Kalendertage (ISO), beide eingeschlossen.
    """
    sql = (
        "SELECT oi.id, oi.order_id, oi.product_id, oi.product_name, oi.package_size, oi.category, oi.source, "
        "oi.quantity, oi.completed_at AS pos_erledigt, oi.lieferant_id, oi.bezug_id, oi.inhalt_menge, "
        "oi.inhalt_einheit, oi.quelle_urspruenglich, o.location, o.ordered_by, o.tag, o.bestellt_am, "
        "o.order_number, o.completed_at AS best_erledigt "
        "FROM order_items oi JOIN orders o ON o.id = oi.order_id "
        "WHERE o.unternehmen_id=? AND oi.deleted_at IS NULL"
    )
    params = [unternehmen_id]
    if tag:
        sql += " AND o.tag=?"
        params.append(tag)
    if von:
        sql += " AND o.tag>=?"
        params.append(von)
    if bis:
        sql += " AND o.tag<=?"
        params.append(bis)
    if standort:
        sql += " AND o.location=?"
        params.append(standort)
    if kategorie:
        sql += " AND oi.category LIKE ?"
        params.append(f"%{kategorie}%")
    if artikel:
        sql += " AND oi.product_name LIKE ?"
        params.append(f"%{artikel}%")
    if quelle:
        sql += " AND oi.source=?"
        params.append(quelle)
    if nur_offene:
        sql += " AND oi.completed_at IS NULL AND o.completed_at IS NULL"
    sql += " ORDER BY o.tag DESC, o.id DESC, oi.id"
    if limit:
        sql += " LIMIT ? OFFSET ?"
        params += [int(limit), int(offset)]
    return con.execute(sql, params).fetchall()


# ------------------------------------------------------- Zusammenfassen

def _norm(text):
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def _inhalt(p):
    try:
        menge = stam.dezimal(p["inhalt_menge"])
    except ValueError:
        menge = None
    einheit = p["inhalt_einheit"] if "inhalt_einheit" in p.keys() else None
    return (menge, einheit) if (menge and menge > 0 and einheit) else (None, None)


def zusammenfassen(zeilen):
    """Gleiche Artikel zusammenzählen, ohne verschiedene Gebindegrößen zu vermischen.

    Gleich ist: derselbe Artikel (``product_id``; bei Altdaten Name) UND dieselbe
    Gebindeangabe. Hat ein Artikel in den Bestellungen verschiedene
    Gebindegrößen, bleiben es getrennte Zeilen mit Warnung. Lässt sich der
    Inhalt über die Umrechnung der Einheiten vergleichen, steht der Gesamtinhalt
    zusätzlich daneben (nur zur Information).

    -> Liste von Gruppen: name, kategorie, einheit, summe, je_standort{}, quelle(n), warnung, positions_ids,
       inhalt_gesamt (Text oder "")
    """
    gruppen = {}
    je_artikel = {}
    for z in zeilen:
        artikel = f"p{z['product_id']}" if z["product_id"] is not None else "n:" + _norm(z["product_name"])
        schluessel = (artikel, _norm(z["package_size"]))
        g = gruppen.get(schluessel)
        if g is None:
            g = gruppen[schluessel] = {
                "artikel": artikel, "product_id": z["product_id"], "name": z["product_name"],
                "kategorie": z["category"] or "", "einheit": z["package_size"] or "", "summe": 0,
                "je_standort": {}, "quellen": set(), "ids": [], "warnung": "", "inhalt_gesamt": "",
                "_inhalt": Decimal(0), "_inhalt_einheit": None, "_inhalt_ok": True, "inhalt_je": "", "_je": None,
            }
            je_artikel.setdefault(artikel, []).append(g)
        menge = int(z["quantity"] or 0)
        g["summe"] += menge
        g["je_standort"][z["location"]] = g["je_standort"].get(z["location"], 0) + menge
        g["quellen"].add(z["source"] or "Ohne Bezugsquelle")
        g["ids"].append(z["id"])
        im, ie = _inhalt(z)
        if im is not None:
            if g["_je"] is None:
                g["_je"] = (im, ie)
            elif g["_je"] != (im, ie):
                g["_je"] = False                      # uneinheitlich: nicht anzeigen
        if im is None:
            g["_inhalt_ok"] = False
        elif g["_inhalt_einheit"] is None:
            g["_inhalt_einheit"] = ie
            g["_inhalt"] += im * menge
        else:
            try:
                g["_inhalt"] += stam.umrechnen(im * menge, ie, g["_inhalt_einheit"])
            except stam.EinheitenFehler:
                g["_inhalt_ok"] = False
    ergebnis = []
    for gruppe_liste in je_artikel.values():
        mehrere = len(gruppe_liste) > 1
        for g in gruppe_liste:
            if mehrere:
                g["warnung"] = ("Derselbe Artikel wurde mit verschiedenen Gebindegrößen bestellt. "
                                "Die Mengen werden nicht zusammengezählt.")
            if g["_inhalt_ok"] and g["_inhalt_einheit"]:
                g["inhalt_gesamt"] = f"{stam.als_kommazahl(g['_inhalt'], 2)} {stam.einheit_text(g['_inhalt_einheit'])}".replace(",00 ", " ")
            if g["_je"]:
                g["inhalt_je"] = f"{stam.als_kommazahl(g['_je'][0], 3).rstrip('0').rstrip(',')} {stam.einheit_text(g['_je'][1])}"
            for k in ("_inhalt", "_inhalt_einheit", "_inhalt_ok", "_je"):
                g.pop(k)
            g["quellen"] = sorted(g["quellen"])
            ergebnis.append(g)
    ergebnis.sort(key=lambda g: ((g["kategorie"] or "").lower(), (g["name"] or "").lower(), g["einheit"]))
    return ergebnis


# ------------------------------------------------------------ Quelle ändern

def quellen_auswahl(con, unternehmen_id):
    """Alle aktiven Bezugsquellen (Lieferanten, interne Produktionsstellen, Sonstige)."""
    return con.execute(
        "SELECT id, name, art FROM stamm_lieferanten WHERE unternehmen_id=? AND aktiv=1 ORDER BY LOWER(name)",
        (unternehmen_id,)).fetchall()


def quelle_aendern(con, unternehmen_id, position_ids, lieferant_id, wer):
    """Ordnet Bestellpositionen bewusst einer anderen Quelle zu.

    Wirkt NUR auf diese Positionen. Die bevorzugte Quelle des Artikels bleibt
    unverändert. Gibt (geaendert, Fehlertext) zurück.
    """
    lieferant = con.execute("SELECT id, name FROM stamm_lieferanten WHERE id=? AND unternehmen_id=? AND aktiv=1",
                            (lieferant_id, unternehmen_id)).fetchone()
    if lieferant is None:
        return 0, "Diese Bezugsquelle gibt es nicht oder sie ist nicht aktiv."
    ids = [int(i) for i in position_ids]
    if not ids:
        return 0, "Es wurden keine Positionen ausgewählt."
    geaendert = 0
    with dbk.transaktion(con):
        stempel = jetzt().replace(tzinfo=None).isoformat(timespec="seconds")
        for pid in ids:
            pos = con.execute(
                "SELECT oi.id, oi.product_id, oi.source, oi.quelle_urspruenglich FROM order_items oi "
                "JOIN orders o ON o.id=oi.order_id WHERE oi.id=? AND o.unternehmen_id=? AND oi.deleted_at IS NULL",
                (pid, unternehmen_id)).fetchone()
            if pos is None:
                continue
            bezug = None
            if pos["product_id"] is not None:
                bezug = con.execute(
                    "SELECT id FROM produkt_haendler WHERE unternehmen_id=? AND product_id=? AND lieferant_id=? AND aktiv=1 "
                    "ORDER BY id LIMIT 1", (unternehmen_id, pos["product_id"], lieferant_id)).fetchone()
            con.execute(
                "UPDATE order_items SET source=?, lieferant_id=?, bezug_id=?, quelle_urspruenglich=COALESCE(quelle_urspruenglich, ?), "
                "quelle_geaendert_am=?, quelle_geaendert_von=? WHERE id=?",
                (lieferant["name"], lieferant["id"], bezug["id"] if bezug else None, pos["source"], stempel, wer, pid))
            geaendert += 1
    if not geaendert:
        return 0, "Es wurde keine passende Bestellposition gefunden."
    return geaendert, ""


# ------------------------------------------------------------ Einkaufslisten

def _aufrunden(wert):
    return int(wert.to_integral_value(rounding=ROUND_CEILING))


def einkaufslisten(con, unternehmen_id, zeilen, mit_preisen=False):
    """Einkaufslisten je Bezugsquelle.

    Je Artikel und Quelle: bestellte Menge, Teilmengen je Standort, benötigte Menge,
    tatsächliche Einkaufsmenge (volle Gebinde), Überschuss; mit ``mit_preisen`` auch
    aktueller Nettopreis und erwartete Kosten.

    Ein fehlender Preis wird NIE als 0 € gerechnet: die Zeile bekommt einen Hinweis,
    die Summe der Quelle wird als „unvollständig“ gekennzeichnet.
    Preise sind die AKTUELLEN Preise – die Liste ist eine Kostenschätzung und ändert
    keine gespeicherte Bestellung.
    """
    zeilen_je_quelle = {}
    for g in zusammenfassen_fuer_einkauf(zeilen):
        zeilen_je_quelle.setdefault(g["quelle"], []).append(g)
    bezuege = {}
    arten = quellen_arten(con, unternehmen_id)
    ergebnis = []
    gesamt = Decimal(0)
    gesamt_fehlt = 0
    for quelle in sorted(zeilen_je_quelle, key=str.lower):
        eintraege = []
        summe = Decimal(0)
        fehlt = 0
        art = arten.get(quelle, "")
        for g in zeilen_je_quelle[quelle]:
            e = dict(g)
            e["hinweise"] = list(g.get("hinweise", []))
            bezug = None
            if g["bezug_id"]:
                bezug = bezuege.get(g["bezug_id"])
                if bezug is None:
                    # Ohne Preisrecht wird der Einkaufspreis gar nicht erst gelesen.
                    preis_spalte = "einkaufspreis" if mit_preisen else "NULL AS einkaufspreis"
                    bezug = con.execute(
                        f"SELECT id, artikelnummer, {preis_spalte}, inhalt_menge, inhalt_einheit, bestelleinheit, aktiv "
                        "FROM produkt_haendler WHERE id=? AND unternehmen_id=?", (g["bezug_id"], unternehmen_id)).fetchone()
                    bezuege[g["bezug_id"]] = bezug
            e["artikelnummer"] = (bezug["artikelnummer"] if bezug and bezug["artikelnummer"] else "") or ""
            e["einkauf_menge"] = g["summe"]
            e["einkauf_einheit"] = g["einheit"]
            e["ueberschuss"] = ""
            # volle Gebinde, wenn das Gebinde der Quelle ein anderes ist als das bestellte
            if bezug is not None:
                bm, be = _inhalt(bezug)
                sm, se = _inhalt({"inhalt_menge": g["inhalt_menge"], "inhalt_einheit": g["inhalt_einheit"]})
                if bm and sm and (be != se or bm != sm):
                    try:
                        benoetigt = stam.umrechnen(sm * g["summe"], se, be)
                        kauf = _aufrunden(benoetigt / bm)
                        e["einkauf_menge"] = kauf
                        e["einkauf_einheit"] = (f"{stam.als_kommazahl(bm, 3)} {stam.einheit_text(be)}").replace(",000", "")
                        rest = Decimal(kauf) * bm - benoetigt
                        e["benoetigt"] = f"{stam.als_kommazahl(benoetigt, 2)} {stam.einheit_text(be)}"
                        e["ueberschuss"] = f"{stam.als_kommazahl(rest, 2)} {stam.einheit_text(be)}" if rest > 0 else ""
                    except stam.EinheitenFehler as exc:
                        e["hinweise"].append("Gebinde der Quelle nicht umrechenbar: " + str(exc) + " Menge bitte von Hand prüfen.")
                        e["einkauf_menge"] = None
            if mit_preisen:
                preis = None
                if bezug is not None and bezug["einkaufspreis"] is not None and e["einkauf_menge"] is not None:
                    preis = stam.dezimal(bezug["einkaufspreis"])
                if art == stam.ART_PRODUKTION:
                    e["preis"] = None
                    e["kosten"] = None
                    e["hinweise"].append("Interne Produktionsstelle – kein Einkaufspreis.")
                elif preis is None:
                    e["preis"] = None
                    e["kosten"] = None
                    fehlt += 1
                    e["hinweise"].append("Kein Einkaufspreis hinterlegt – nicht in der Summe.")
                else:
                    e["preis"] = preis
                    e["kosten"] = preis * e["einkauf_menge"]
                    summe += e["kosten"]
            eintraege.append(e)
        if not mit_preisen:
            for e in eintraege:
                e.pop("bezug_id", None)
        ergebnis.append({"quelle": quelle, "art": art, "eintraege": eintraege,
                         "summe": summe if mit_preisen else None, "fehlt": fehlt})
        gesamt += summe
        gesamt_fehlt += fehlt
    return {"quellen": ergebnis, "gesamt": gesamt if mit_preisen else None, "gesamt_fehlt": gesamt_fehlt,
            "mit_preisen": mit_preisen}


def zusammenfassen_fuer_einkauf(zeilen):
    """Wie ``zusammenfassen``, aber zusätzlich getrennt nach Quelle und Bezugszeile."""
    gruppen = {}
    for z in zeilen:
        quelle = z["source"] or "Ohne Bezugsquelle"
        artikel = f"p{z['product_id']}" if z["product_id"] is not None else "n:" + _norm(z["product_name"])
        schluessel = (quelle, artikel, _norm(z["package_size"]), z["bezug_id"], z["inhalt_menge"], z["inhalt_einheit"])
        g = gruppen.get(schluessel)
        if g is None:
            g = gruppen[schluessel] = {
                "quelle": quelle, "name": z["product_name"], "kategorie": z["category"] or "",
                "einheit": z["package_size"] or "", "summe": 0, "je_standort": {}, "bezug_id": z["bezug_id"],
                "inhalt_menge": z["inhalt_menge"], "inhalt_einheit": z["inhalt_einheit"], "hinweise": [],
                "ids": [], "product_id": z["product_id"], "quelle_geaendert": bool(z["quelle_urspruenglich"]),
            }
        g["summe"] += int(z["quantity"] or 0)
        g["je_standort"][z["location"]] = g["je_standort"].get(z["location"], 0) + int(z["quantity"] or 0)
        g["ids"].append(z["id"])
    liste = list(gruppen.values())
    # verschiedene Gebindegrößen desselben Artikels bei derselben Quelle: Warnung
    je = {}
    for g in liste:
        je.setdefault((g["quelle"], g["product_id"] if g["product_id"] is not None else _norm(g["name"])), []).append(g)
    for gl in je.values():
        if len(gl) > 1:
            for g in gl:
                g["hinweise"].append("Derselbe Artikel mit verschiedenen Gebindegrößen – nicht zusammengezählt.")
    liste.sort(key=lambda g: (g["quelle"].lower(), (g["kategorie"] or "").lower(), (g["name"] or "").lower()))
    return liste


def quellen_arten(con, unternehmen_id):
    return {r["name"]: r["art"] for r in con.execute(
        "SELECT name, art FROM stamm_lieferanten WHERE unternehmen_id=?", (unternehmen_id,)).fetchall()}


# ------------------------------------------------------- Bestellliste (Verwaltung)

def _bestellfilter(unternehmen_id, erledigt, standort="", monat="", suche=""):
    wo = ["o.unternehmen_id=?"]
    par = [unternehmen_id]
    wo.append("o.completed_at IS NOT NULL" if erledigt else "o.completed_at IS NULL")
    if standort:
        wo.append("o.location=?")
        par.append(standort)
    if monat and monat != "alle":
        wo.append("substr(o.tag,1,7)=?")
        par.append(monat)
    suche = (suche or "").strip()
    if suche:
        wo.append("op_passt(COALESCE(o.order_number,'')||' '||COALESCE(o.ordered_by,'')||' '||COALESCE(o.note,'')||' '||COALESCE(o.location,'')||' '||COALESCE(o.tag,'')||' '||"
                  "COALESCE((SELECT group_concat(COALESCE(i.product_name,'')||' '||COALESCE(i.source,''), ' ') FROM order_items i WHERE i.order_id=o.id "
                  "AND i.unternehmen_id=o.unternehmen_id AND i.deleted_at IS NULL), ''), ?)")
        par.append(suche)
    return " AND ".join(wo), par


def bestellliste(con, unternehmen_id, erledigt=False, standort="", monat="", suche="", seite=1, groesse=40):
    """Eine Seite Bestellungen (ohne PDF-Bündel) samt Gesamtzahl. Filter und Seiten laufen im Server."""
    wo, par = _bestellfilter(unternehmen_id, erledigt, standort, monat, suche)
    gesamt = con.execute(f"SELECT COUNT(*) FROM orders o WHERE {wo}", par).fetchone()[0]
    seite = max(1, int(seite or 1))
    zeilen = con.execute(
        "SELECT o.id, o.order_number, o.location, o.ordered_by, o.buyer_group, o.note, o.pdf_filename, "
        "o.order_image_filename, o.completed_at, o.created_at, o.tag, o.bestellt_am FROM orders o "
        f"WHERE {wo} ORDER BY COALESCE(o.bestellt_am,'') DESC, o.id DESC LIMIT ? OFFSET ?",
        par + [groesse, (seite - 1) * groesse]).fetchall()
    return zeilen, gesamt


def positionen_zu(con, unternehmen_id, order_ids):
    """Alle Positionen der angegebenen Bestellungen in EINER Abfrage -> {order_id: [Zeilen]}."""
    ids = [int(i) for i in order_ids]
    ergebnis = {i: [] for i in ids}
    if not ids:
        return ergebnis
    for z in con.execute(
        "SELECT i.* FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.unternehmen_id=? "
        "AND i.deleted_at IS NULL AND i.order_id IN (" + ",".join("?" for _ in ids) + ") "
        "ORDER BY i.category, i.product_name", [unternehmen_id] + ids).fetchall():
        ergebnis[z["order_id"]].append(z)
    return ergebnis


def bestell_zahlen(con, unternehmen_id):
    z = con.execute(
        "SELECT SUM(CASE WHEN completed_at IS NULL THEN 1 ELSE 0 END) AS offen, COUNT(*) AS alle "
        "FROM orders WHERE unternehmen_id=?", (unternehmen_id,)).fetchone()
    return int(z["offen"] or 0), int(z["alle"] or 0)


def bestell_standorte(con, unternehmen_id, erledigt=False):
    return [r[0] for r in con.execute(
        "SELECT DISTINCT location FROM orders WHERE unternehmen_id=? AND completed_at IS "
        + ("NOT NULL" if erledigt else "NULL") + " ORDER BY LOWER(location)", (unternehmen_id,)).fetchall()]


def bestell_monate(con, unternehmen_id):
    return [r[0] for r in con.execute(
        "SELECT DISTINCT substr(tag,1,7) AS m FROM orders WHERE unternehmen_id=? AND completed_at IS NOT NULL "
        "AND tag IS NOT NULL ORDER BY m DESC", (unternehmen_id,)).fetchall()]


def offene_ids(con, unternehmen_id, standort=""):
    wo, par = _bestellfilter(unternehmen_id, False, standort)
    return [r[0] for r in con.execute(f"SELECT o.id FROM orders o WHERE {wo} ORDER BY o.id", par).fetchall()]
