#!/usr/bin/env python3
"""Lieferantenpreise: nur vorgegebene Lieferanten beobachten und einfach fragen, ob ein neuer Preis gelten soll.

Regeln (Auftrag des Betreibers vom 29.12.2026)
* Im Postfach wird nur nach Mails von Lieferanten gesucht, die auf der Liste stehen (``rechnung_abruf = 1``).
* Auf die Liste kommt ein Lieferant ausschließlich dadurch, dass jemand seine erste Rechnung von Hand hochlädt.
* Hat ein angelegter Artikel auf einer Rechnung einen anderen Preis, entsteht genau eine Frage: übernehmen oder behalten.
  „Ja“ läuft über ``rechnungen.uebernehmen`` und damit über die zentrale Preisfunktion – die Rezepte rechnen sich neu.
* Alles andere auf den Rechnungen (unbekannte Artikel, gleiche Preise, Pfand, Fracht) fragt nie nach.

``stamm_lieferanten.rechnung_abruf``: leer = noch nie von Hand hochgeladen, 1 = wird beobachtet, 0 = bewusst abgeschaltet.
``stamm_lieferanten.rechnung_absender``: Mailadressen oder Domains, von denen dieser Lieferant Rechnungen schickt.
"""
import re
from email.header import decode_header, make_header
from email.utils import parseaddr

import datenbank as dbk
import kalkulation as kalk
import mailbasis as mab
import rechnungen as rg
import stammdaten as stam

RUECKBLICK_TAGE = 90          # Knopf „Jetzt im Postfach nachsehen“
# Bei diesen Anbietern steht hinter dem @ keine Firma: hier zählt nur die vollständige Adresse
SAMMELANBIETER = {"gmail.com", "googlemail.com", "gmx.de", "gmx.net", "web.de", "t-online.de", "hotmail.de", "hotmail.com", "outlook.com", "outlook.de",
                  "yahoo.de", "yahoo.com", "icloud.com", "me.com", "freenet.de", "arcor.de", "live.de", "mail.de", "posteo.de", "aol.com", "1und1.de", "online.de"}
_ALLGEMEIN = {"gmbh", "mbh", "firma", "handel", "grosshandel", "handels", "lebensmittel", "molkerei", "eis", "obst", "gemuese", "frische", "getraenke",
              "service", "deutschland", "nord", "sued", "west", "company", "shop", "online", "rechnung", "invoice", "vertrieb", "partner"}


def init(db_pfad):
    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            struktur(con)
    finally:
        con.close()


def struktur(con):
    """Additiv und mehrfach ausführbar. Beim ersten Mal kommen die Lieferanten auf die Liste, deren Rechnungen schon von Hand
    hochgeladen oder deren Preise schon übernommen wurden – sonst wäre die Liste nach der Umstellung leer."""
    dbk.spalte_ergaenzen(con, "stamm_lieferanten", "rechnung_absender", "TEXT NOT NULL DEFAULT ''")
    if dbk.spalte_ergaenzen(con, "stamm_lieferanten", "rechnung_abruf", "INTEGER"):
        con.execute("""UPDATE stamm_lieferanten SET rechnung_abruf=1 WHERE aktiv=1 AND id IN (
                         SELECT r.lieferant_id FROM rg_rechnungen r WHERE r.unternehmen_id=stamm_lieferanten.unternehmen_id AND r.lieferant_id IS NOT NULL
                           AND (r.quelle='upload' OR EXISTS (SELECT 1 FROM rg_positionen p WHERE p.rechnung_id=r.id AND p.status='uebernommen')))""")


# ================================================================== Liste der Lieferanten

def liste(con, uid):
    """Alle Lieferanten, die einmal auf die Liste gekommen sind (auch abgeschaltete), mit letzter Rechnung."""
    return con.execute(
        """SELECT l.*, (SELECT MAX(r.rechnungsdatum) FROM rg_rechnungen r WHERE r.lieferant_id=l.id AND r.unternehmen_id=l.unternehmen_id) AS letzte_rechnung,
                  (SELECT COUNT(*) FROM rg_rechnungen r WHERE r.lieferant_id=l.id AND r.unternehmen_id=l.unternehmen_id) AS anzahl
           FROM stamm_lieferanten l WHERE l.unternehmen_id=? AND l.rechnung_abruf IS NOT NULL AND l.aktiv=1
           ORDER BY l.rechnung_abruf DESC, l.name COLLATE NOCASE""", (uid,)).fetchall()


def beobachtete(con, uid):
    return con.execute("SELECT * FROM stamm_lieferanten WHERE unternehmen_id=? AND aktiv=1 AND rechnung_abruf=1 ORDER BY id", (uid,)).fetchall()


def _regeln(text):
    """'Rechnung@Milch.de, www.nord.de' -> ['rechnung@milch.de', 'nord.de']"""
    ergebnis = []
    for teil in re.split(r"[\s,;]+", str(text or "").lower()):
        teil = teil.strip("<>()\"'")
        teil = re.sub(r"^(https?://)?(www\.)?", "", teil).strip("/").lstrip("@")
        if teil and teil not in ergebnis:
            ergebnis.append(teil)
    return ergebnis


def absender_pruefen(text):
    """Eingabe des Betreibers -> bereinigter Text. Wirft RgFehler bei unbrauchbaren Angaben."""
    regeln = _regeln(text)
    for r in regeln:
        if not re.fullmatch(r"(?:[a-z0-9._%+\-]+@)?(?:[a-z0-9äöüß\-]+\.)+[a-z]{2,24}", r):
            raise rg.RgFehler(f"„{r[:60]}“ ist keine Mailadresse und keine Internetadresse (Beispiel: rechnung@firma.de oder firma.de).")
        if "@" not in r and r in SAMMELANBIETER:
            raise rg.RgFehler(f"Bei {r} haben viele verschiedene Leute eine Adresse. Bitte die vollständige Mailadresse des Lieferanten eintragen.")
    if len(regeln) > 10:
        raise rg.RgFehler("Bitte höchstens zehn Adressen eintragen.")
    return ", ".join(regeln)


def _holen(con, uid, lid):
    l = con.execute("SELECT * FROM stamm_lieferanten WHERE id=? AND unternehmen_id=?", (lid, uid)).fetchone()
    if not l:
        raise rg.RgFehler("Diesen Lieferanten gibt es nicht.")
    return l


def einstellen(con, uid, lid, an=None, absender=None):
    """Beobachten ein- oder ausschalten, Absenderadressen ändern. Neu auf die Liste kommt man hier nicht (nur über eine Rechnung von Hand)."""
    l = _holen(con, uid, lid)
    if l["rechnung_abruf"] is None:
        raise rg.RgFehler(f"Für {l['name']} bitte zuerst eine Rechnung von Hand hochladen. Danach steht der Lieferant auf der Liste.")
    if absender is not None:
        con.execute("UPDATE stamm_lieferanten SET rechnung_absender=? WHERE id=? AND unternehmen_id=?", (absender_pruefen(absender), lid, uid))
    if an is not None:
        con.execute("UPDATE stamm_lieferanten SET rechnung_abruf=? WHERE id=? AND unternehmen_id=?", (1 if an else 0, lid, uid))
    return l["name"]


def _eigene_domains():
    try:
        konten = mab.konten_laden() or {}
    except Exception:
        konten = {}
    werte = [str((k or {}).get("benutzer") or "") for k in (konten.values() if isinstance(konten, dict) else konten) if isinstance(k, dict)]
    return {w.split("@")[-1].lower() for w in werte if "@" in w} | {"opapeters.de"}


def absender_aus_text(text):
    """Firmenadressen, die auf der Rechnung stehen (höchstens drei) – als Vorschlag für die Mailsuche."""
    eigene, gefunden = _eigene_domains(), []
    t = str(text or "").lower()
    for domain in re.findall(r"[a-z0-9._%+\-]+@((?:[a-z0-9\-]+\.)+[a-z]{2,24})\b", t) + re.findall(r"\bwww\.((?:[a-z0-9\-]+\.)+[a-z]{2,24})\b", t):
        if domain not in gefunden and domain not in SAMMELANBIETER and not any(domain == e or domain.endswith("." + e) for e in eigene):
            gefunden.append(domain)
    return gefunden[:3]


def nach_upload(con, uid, rid, text=""):
    """Eine von Hand hochgeladene Rechnung ist da: ihr Lieferant wird ab jetzt beobachtet (außer er wurde bewusst abgeschaltet).
    -> Meldung oder leer. Ohne erkannten Lieferanten passiert das, sobald er auf der Rechnung festgelegt ist."""
    r = rg.rechnung(con, uid, rid)
    if not r:
        return ""
    if r["quelle"] != "upload":           # kam schon per Mail, jetzt bewusst von Hand: gilt wie ein Upload
        con.execute("UPDATE rg_rechnungen SET quelle='upload' WHERE id=? AND unternehmen_id=?", (rid, uid))
    if not r["lieferant_id"]:
        return ""
    l = _holen(con, uid, r["lieferant_id"])
    if not l["rechnung_absender"]:
        domains = absender_aus_text(text)
        if domains:
            con.execute("UPDATE stamm_lieferanten SET rechnung_absender=? WHERE id=? AND unternehmen_id=?", (", ".join(domains), l["id"], uid))
    if l["rechnung_abruf"] is None:
        con.execute("UPDATE stamm_lieferanten SET rechnung_abruf=1 WHERE id=? AND unternehmen_id=?", (l["id"], uid))
        return f"{l['name']} steht jetzt auf der Liste. Künftige Rechnungen per Mail werden automatisch verglichen."
    return ""


# ================================================================== Mailfilter

def _worte(text):
    t = str(text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return [w for w in re.split(r"[^a-z0-9]+", t) if w]


def lieferant_zum_absender(lieferanten, von):
    """Zu welchem der Lieferanten gehört diese Absenderzeile? -> Lieferant oder None. Eingetragene Adressen gehen vor, sonst muss der Name passen."""
    try:
        von = str(make_header(decode_header(str(von or ""))))
    except Exception:
        von = str(von or "")
    anzeige, adresse = parseaddr(von)
    adresse = adresse.lower().strip()
    if "@" not in adresse:
        return None
    domain = adresse.split("@")[-1]
    for l in lieferanten:
        regeln = _regeln(l["rechnung_absender"])
        mail = (l["email"] or "").strip().lower()
        if "@" in mail:
            regeln.append(mail)
            if mail.split("@")[-1] not in SAMMELANBIETER:
                regeln.append(mail.split("@")[-1])
        for r in regeln:
            if (adresse == r) if "@" in r else (domain == r or domain.endswith("." + r)):
                return l
    im_absender = stam.schluessel(anzeige + " " + ("" if domain in SAMMELANBIETER else domain))
    absender_worte = set(_worte(anzeige)) | (set() if domain in SAMMELANBIETER else set(_worte(domain)))
    treffer = []
    for l in lieferanten:
        eigen = [w for w in _worte(l["name"]) if len(w) >= 4 and w not in _ALLGEMEIN]
        if (len(l["schluessel"]) >= 4 and l["schluessel"] in im_absender) or (eigen and eigen[0] in absender_worte):
            treffer.append(l)
    return treffer[0] if len(treffer) == 1 else None


def absender_filter(con, uid):
    """-> Funktion(Absenderzeile) -> Lieferant oder None. ``None`` statt einer Funktion: Es steht kein Lieferant auf der Liste."""
    lieferanten = [dict(l) for l in beobachtete(con, uid)]
    if not lieferanten:
        return None
    return lambda von: lieferant_zum_absender(lieferanten, von)


# ================================================================== Preisfragen

def _abweichend(alt, neu):
    if alt is None:
        return True
    diff = abs(float(neu) - float(alt))
    return diff >= 0.005 or (float(alt) > 0 and diff / float(alt) >= 0.005 and diff > 0.00005)


def fragen(con, uid):
    """Die offenen Preisfragen: je Bezugsquelle höchstens eine, immer aus der neuesten Rechnung. -> Liste von Dicts"""
    zeilen = con.execute(
        """SELECT p.*, r.rechnungsnummer, r.rechnungsdatum, r.lieferant_id, r.lieferant_name, r.quelle, r.verfahren, h.einkaufspreis AS heute, h.preis_stand,
                  h.inhalt_menge AS geb_menge, h.inhalt_einheit AS geb_einheit, a.name AS artikel, a.package_size, a.bevorzugt_bezug_id, a.kalk_methode
           FROM rg_positionen p
           JOIN rg_rechnungen r ON r.id=p.rechnung_id AND r.unternehmen_id=p.unternehmen_id
           JOIN stamm_lieferanten l ON l.id=r.lieferant_id AND l.unternehmen_id=p.unternehmen_id
           JOIN produkt_haendler h ON h.id=p.bezug_id AND h.product_id=p.product_id AND h.unternehmen_id=p.unternehmen_id AND h.lieferant_id=r.lieferant_id
           JOIN products a ON a.id=p.product_id AND a.unternehmen_id=p.unternehmen_id
           WHERE p.unternehmen_id=? AND p.art='artikel' AND r.art<>'gutschrift' AND h.aktiv=1 AND a.deleted_at IS NULL AND p.neuer_preis IS NOT NULL
             AND (p.status='uebernommen' OR p.blockiert=0) AND (r.quelle='upload' OR (l.rechnung_abruf=1 AND l.aktiv=1))
           ORDER BY COALESCE(r.rechnungsdatum,'') DESC, r.id DESC, p.id DESC""", (uid,)).fetchall()
    erledigt, ergebnis = set(), []
    abgelehnt = {}
    for z in zeilen:
        if z["status"] == "ignoriert" and z["entschieden_von"]:
            abgelehnt.setdefault(z["bezug_id"], []).append(z["neuer_preis"])
    for z in zeilen:
        if z["bezug_id"] in erledigt:
            continue
        erledigt.add(z["bezug_id"])               # nur die neueste Rechnung zählt, auch wenn sie schon entschieden ist
        if z["status"] not in ("offen", "bereit") or not _abweichend(z["heute"], z["neuer_preis"]):
            continue
        if z["rechnungsdatum"] and (z["preis_stand"] or "")[:10] > z["rechnungsdatum"]:
            continue                              # ein neuerer Preis ist schon hinterlegt
        if any(not _abweichend(p, z["neuer_preis"]) for p in abgelehnt.get(z["bezug_id"], [])):
            continue                              # genau dieser Preis wurde schon abgelehnt
        d = dict(z)
        d["prozent"] = ((d["neuer_preis"] - d["heute"]) / d["heute"] * 100) if d["heute"] else None
        d["sehr_auffaellig"] = d["prozent"] is not None and abs(d["prozent"]) >= float(rg.UNGLAUBLICH_PROZENT)
        ergebnis.append(d)
    return sorted(ergebnis, key=lambda d: ((d["lieferant_name"] or "").lower(), (d["artikel"] or "").lower()))


def rezepte_zum_artikel(con, uid, product_id):
    """Namen der Rezepte, in denen der Artikel steckt (auch über Unterrezepte)."""
    ids = kalk.betroffene_rezepte(con, uid, product_id)
    return [z["name"] for z in (kalk.rezept_holen(con, uid, i) for i in ids) if z]


def beantworten(con, uid, position_id, ja, wer, preis="", bestaetigt=False):
    """Antwort auf eine Preisfrage. -> Meldung. In einer Transaktion aufrufen."""
    f = next((x for x in fragen(con, uid) if x["id"] == position_id), None)
    if not f:
        raise rg.RgFehler("Diese Frage ist schon beantwortet oder überholt.")
    if not ja:
        rg.ignorieren(con, uid, position_id, wer)
        return f"„{f['artikel']}“ bleibt beim bisherigen Preis."
    if preis and preis != f"{f['neuer_preis']:.4f}":
        raise rg.RgFehler("Der Preis hat sich seit der Anzeige geändert. Bitte noch einmal ansehen.")
    if f["sehr_auffaellig"] and not bestaetigt:
        raise rg.RgFehler(f"Der Preis von „{f['artikel']}“ ändert sich um mehr als 100 %. Bitte zusätzlich den Haken „Der Preis stimmt“ setzen.")
    # Alter der Rechnung ist oben geprüft; ohne Rechnungsdatum entscheidet der Mensch, der den Hinweis gesehen hat
    rg.uebernehmen(con, uid, position_id, wer, trotzdem=bool(f["sehr_auffaellig"] or not f["rechnungsdatum"]))
    return f"Neuer Preis für „{f['artikel']}“ übernommen." + rezept_meldung(con, uid, f["product_id"], f["bezug_id"])


def rezept_meldung(con, uid, product_id, bezug_id=None):
    a = con.execute("SELECT bevorzugt_bezug_id, kalk_methode FROM products WHERE id=? AND unternehmen_id=?", (product_id, uid)).fetchone()
    namen = rezepte_zum_artikel(con, uid, product_id)
    if not a or not namen:
        return ""
    if not rechnet_mit(a, bezug_id):
        return " Die Rezepte rechnen bei diesem Artikel mit einer anderen Bezugsquelle und bleiben gleich."
    return " Neu gerechnet: " + ", ".join(namen[:4]) + (f" und {len(namen) - 4} weitere" if len(namen) > 4 else "") + "."


def rechnet_mit(artikel, bezug_id):
    """Fließt der Preis dieser Bezugsquelle in die Rezepte ein?"""
    methode = artikel["kalk_methode"] or "bevorzugt"
    return methode == "guenstigster" or (methode == "bevorzugt" and (not artikel["bevorzugt_bezug_id"] or artikel["bevorzugt_bezug_id"] == bezug_id))
