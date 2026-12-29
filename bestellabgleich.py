"""Bestellabgleich mit opapeters.de – keine Bestellung geht nach einem Ausfall verloren.

Bisher hat nur die Webseite Bestellungen an ``/api/webshop-bestellung`` geschickt.
War die Zentrale in diesem Moment nicht erreichbar, hat die Webseite höchstens
die Vorgänge der letzten drei Stunden noch einmal geschickt. Alles, was länger
ausfiel, fehlte danach.

Dieses Modul ergänzt den bestehenden Weg, es ersetzt ihn nicht:

1. **Eingangspuffer.** Kommt eine Bestellung an, kann aber gerade nicht in der
   Datenbank gespeichert werden (zum Beispiel weil die Datei gesperrt ist),
   wird die unterschriebene Sendung unverändert in ``DATA_DIR/eingang`` abgelegt
   (nur für den Dienst lesbar). Die Webseite bekommt trotzdem einen Fehler
   zurück und wiederholt – doppelt kann dadurch nichts entstehen.
2. **Nachfragen bei der Webseite.** Die Zentrale fragt die Webseite selbst nach
   Bestellungen: automatisch alle 15 Minuten, nach jedem Neustart, und auf
   Knopfdruck für einen frei wählbaren Zeitraum. Die Webseite (WordPress-Plugin
   ``wordpress/opa-peters-bestelluebertragung``) hält jede Sendung, bis die
   Zentrale den Empfang bestätigt hat – ohne zeitliche Grenze.
3. **Ergänzen, Bearbeitetes nie überschreiben.** Der Abgleich legt fehlende
   Vorgänge an. Was es schon gibt, bleibt unverändert – mit einer Ausnahme:
   Hält die Webseite eine geänderte Fassung noch als unbestätigt fest, wird die
   Änderung übernommen, genau wie bei der direkten Übergabe. In der Verwaltung
   bearbeitete Aufträge bleiben auch dann unverändert. Bewusst gelöschte Vorgänge (``kb_geloescht``) werden
   nicht wieder angelegt. An Kunden geht keine Mail (der Kundenauftrag kennt
   keinen automatischen Versand mehr), Gerätebuchungen entstehen nur für neu
   angelegte Vorgänge, genau wie bei der normalen Übergabe.

Kein Protokoll enthält Kundendaten: festgehalten werden nur Quelle, Nummer,
Zählwerte und technische Fehlermeldungen.
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

import datenbank as dbk

try:
    from zoneinfo import ZoneInfo
    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:      # pragma: no cover
    BERLIN = None

DB_PFAD = None
DATEN = None
KB = None
H = {}       # Helfer aus app.py: verarbeiten(daten, wie) -> (ok, meldung, id, neu); unternehmen_setzen(uid) (Kontext); stamm(); melden(text); sperre

STANDARD_ADRESSE = "https://www.opapeters.de/wp-json/opa-peters/v1/abgleich"
PRO_SEITE = 10                 # kleine Pakete: schont beide Server
PAUSE_ZWISCHEN_SEITEN = 0.5    # Sekunden
MAX_ANTWORT_LISTE = 8 * 1024 * 1024
MAX_ANTWORT_EINTRAG = 26 * 1024 * 1024
ZEITLIMIT = 30                 # Sekunden je Anfrage
AUTOMATIK_MINUTEN_STANDARD = 15
START_VERZOEGERUNG = 90        # Sekunden nach dem Programmstart
RUECKBLICK_TAGE = 2            # Überlappung des automatischen Zeitfensters
ERSTER_RUECKBLICK_TAGE = 3     # erstes automatisches Fenster ohne frühere Synchronisierung
WARTEN_MAX_MINUTEN = 60        # längster Abstand zwischen zwei Versuchen nach Fehlern

# Bestellarten. Die Liste ist offen: unbekannte Quellen erscheinen mit ihrem eigenen Namen.
ARTEN = [
    ("eistorte", "Eistorten"),
    ("eispraline", "Eispralinen"),
    ("hochzeitstorte", "Hochzeitseistorten"),
    ("eisvitrine", "Eisvitrinen"),
    ("eistonne", "Eistonnen"),
    ("weitere", "Weitere Bestellungen"),
]
ARTEN_NAMEN = dict(ARTEN)

_lauf_sperre = threading.Lock()          # nur ein Abgleich zur Zeit (automatisch oder von Hand)
_automatik = {"thread": None, "stop": False}


class AbgleichFehler(Exception):
    """Fehler, der den ganzen Lauf betrifft (Webseite nicht erreichbar, Unterschrift falsch …)."""


# ------------------------------------------------------------------ Grundlagen

def jetzt():
    return datetime.now(BERLIN).replace(tzinfo=None) if BERLIN else datetime.now()


def zeitstempel(dt=None):
    return (dt or jetzt()).strftime("%Y-%m-%d %H:%M:%S")


def _con():
    return dbk.verbinden(DB_PFAD)


def init(db_pfad, daten_ordner, kb_modul, helfer=None):
    global DB_PFAD, DATEN, KB
    DB_PFAD, DATEN, KB = db_pfad, daten_ordner, kb_modul
    H.update(helfer or {})
    con = _con()
    try:
        with dbk.transaktion(con):
            struktur(con)
    finally:
        con.close()
    con = _con()
    try:
        with dbk.transaktion(con):     # Läufe, die ein Absturz unterbrochen hat, sichtbar abschließen
            con.execute("UPDATE kb_abgleich_laeufe SET status='abgebrochen', beendet_am=?, meldung='Durch Neustart unterbrochen – wird automatisch nachgeholt.' WHERE status='laeuft'",
                        (zeitstempel(),))
    finally:
        con.close()
    os.makedirs(eingang_ordner(), mode=0o700, exist_ok=True)
    try:
        os.chmod(eingang_ordner(), 0o700)
    except OSError:
        pass


def struktur(con):
    """Additiv, beliebig oft ausführbar."""
    con.execute("""CREATE TABLE IF NOT EXISTS kb_abgleich_laeufe (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1,
        art TEXT NOT NULL, von TEXT, bis TEXT, arten TEXT,
        gestartet_am TEXT NOT NULL, beendet_am TEXT, status TEXT NOT NULL DEFAULT 'laeuft',
        neu INTEGER NOT NULL DEFAULT 0, vorhanden INTEGER NOT NULL DEFAULT 0,
        geloescht INTEGER NOT NULL DEFAULT 0, fehlgeschlagen INTEGER NOT NULL DEFAULT 0,
        geprueft INTEGER NOT NULL DEFAULT 0, seiten INTEGER NOT NULL DEFAULT 0,
        meldung TEXT, fehlerliste TEXT, gestartet_von TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS kb_abgleich_laeufe_zeit ON kb_abgleich_laeufe(gestartet_am)")
    con.execute("""CREATE TABLE IF NOT EXISTS kb_abgleich_zustand (
        unternehmen_id INTEGER PRIMARY KEY, letzte_erfolgreiche TEXT, abgedeckt_ab TEXT,
        fehlversuche INTEGER NOT NULL DEFAULT 0, naechster_versuch TEXT, letzter_fehler TEXT,
        letzter_versuch TEXT, webseite_arten TEXT, webseite_stand TEXT)""")


def adresse():
    """Adresse der Schnittstelle auf der Webseite. Im Testbetrieb nur, wenn ausdrücklich gesetzt."""
    eigen = (os.environ.get("WORDPRESS_ABGLEICH_URL") or "").strip().rstrip("/")
    if eigen:
        return eigen
    if os.environ.get("TEST_MODUS") == "1":
        return ""
    return STANDARD_ADRESSE


def geheimnis():
    return os.environ.get("WEBSHOP_SECRET", "")


def eingerichtet():
    return bool(adresse() and geheimnis())


def automatik_minuten():
    try:
        wert = int(os.environ.get("OP_ABGLEICH_MINUTEN") or AUTOMATIK_MINUTEN_STANDARD)
    except ValueError:
        wert = AUTOMATIK_MINUTEN_STANDARD
    return wert        # 0 = Automatik aus


# ------------------------------------------------------------------ Bestellart erkennen

def art_von(daten):
    """Bestellart eines Vorgangs aus Quelle und Positionen (gleiche Regeln wie auf der Webseite)."""
    daten = daten or {}
    if daten.get("bestellart") and str(daten.get("bestellart")) in ARTEN_NAMEN:
        return str(daten["bestellart"])
    quelle = str(daten.get("quelle") or "webshop").strip().lower()
    if quelle == "reservierung":
        return "eisvitrine"
    if quelle == "eistonne":
        return "eistonne"
    if quelle not in ("webshop", ""):
        return quelle            # künftige Bestellart: erscheint mit eigenem Namen
    text = " ".join(f"{p.get('produkt') or ''} {p.get('variante') or ''}".lower()
                    for p in (daten.get("posten") or []) if isinstance(p, dict))
    if "hochzeit" in text:
        return "hochzeitstorte"
    if "praline" in text:
        return "eispraline"
    if "torte" in text:
        return "eistorte"
    return "weitere"


def art_name(art):
    return ARTEN_NAMEN.get(art, str(art or "").replace("_", " ").capitalize() or "Weitere Bestellungen")


# ------------------------------------------------------------------ Unterschriften

def _kanonisch(methode, route, parameter, zeit, nonce, rumpf=b""):
    abfrage = "&".join(f"{k}={parameter[k]}" for k in sorted(parameter))
    return "\n".join(["op-abgleich-v1", str(zeit), nonce, methode.upper(), route, abfrage,
                      hashlib.sha256(rumpf or b"").hexdigest()]).encode("utf-8")


def anfrage_signatur(schluessel, methode, route, parameter, zeit, nonce, rumpf=b""):
    return hmac.new(schluessel.encode("utf-8"), _kanonisch(methode, route, parameter, zeit, nonce, rumpf), hashlib.sha256).hexdigest()


def antwort_signatur(schluessel, nonce, rumpf):
    return hmac.new(schluessel.encode("utf-8"), b"op-abgleich-antwort-v1\n" + nonce.encode("utf-8") + b"\n" + rumpf,
                    hashlib.sha256).hexdigest()


_ERLAUBT = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-,.:")


def _parameter_pruefen(parameter):
    for k, v in parameter.items():
        if not set(str(k)) <= _ERLAUBT or not set(str(v)) <= _ERLAUBT:
            raise ValueError("Unzulässiges Zeichen in einer Abfrage.")


def _anfrage(methode, route, parameter=None, rumpf=None, grenze=MAX_ANTWORT_LISTE):
    """Eine unterschriebene Anfrage an die Webseite. Die Antwort muss ebenfalls unterschrieben sein."""
    basis, schluessel = adresse(), geheimnis()
    if not basis or not schluessel:
        raise AbgleichFehler("Der Abgleich ist nicht eingerichtet (WEBSHOP_SECRET oder Adresse fehlt).")
    parameter = {k: str(v) for k, v in (parameter or {}).items() if v not in (None, "")}
    _parameter_pruefen(parameter)
    daten = json.dumps(rumpf, ensure_ascii=False).encode("utf-8") if rumpf is not None else b""
    zeit, nonce = int(time.time()), secrets.token_hex(16)
    parameter["n"] = nonce          # jede Adresse einmalig: kein Zwischenspeicher (Cache) kann eine alte Antwort liefern
    url = f"{basis}/{route}"
    if parameter:
        url += "?" + urllib.parse.urlencode(sorted(parameter.items()))
    kopf = {
        "X-OP-Zeit": str(zeit), "X-OP-Nonce": nonce,
        "X-OP-Signatur": anfrage_signatur(schluessel, methode, route, parameter, zeit, nonce, daten),
        "Accept": "application/json", "User-Agent": "OPA-PETERS-Zentrale-Abgleich/1",
    }
    if rumpf is not None:
        kopf["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=daten if rumpf is not None else None, headers=kopf, method=methode.upper())
    try:
        with urllib.request.urlopen(req, timeout=ZEITLIMIT) as antwort:
            inhalt = antwort.read(grenze + 1)
            sig = antwort.headers.get("X-OP-Signatur", "")
    except urllib.error.HTTPError as f:
        raise AbgleichFehler(f"Die Webseite antwortete mit Fehler {f.code}.") from None
    except (urllib.error.URLError, TimeoutError, OSError) as f:
        raise AbgleichFehler(f"Die Webseite ist nicht erreichbar ({type(f).__name__}).") from None
    if len(inhalt) > grenze:
        raise AbgleichFehler("Die Antwort der Webseite ist zu groß.")
    if not sig or not hmac.compare_digest(antwort_signatur(schluessel, nonce, inhalt), sig.strip()):
        raise AbgleichFehler("Die Antwort der Webseite ist nicht korrekt unterschrieben.")
    try:
        ergebnis = json.loads(inhalt.decode("utf-8"))
    except Exception:
        raise AbgleichFehler("Die Antwort der Webseite ist kein gültiges JSON.") from None
    if not isinstance(ergebnis, dict) or not ergebnis.get("ok"):
        raise AbgleichFehler("Die Webseite meldet einen Fehler: " + str((ergebnis or {}).get("fehler") or "unbekannt")[:200])
    return ergebnis


# ------------------------------------------------------------------ Vorhanden? Gelöscht?

def zustand_von(con, uid, quelle, fremd_id, bestellnummer="", daten=None, nachgebaut=False):
    """'geloescht', 'vorhanden' oder 'fehlt'. Prüft Kennung UND Bestellnummer, damit nichts doppelt entsteht."""
    if con.execute("SELECT 1 FROM kb_geloescht WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, uid)).fetchone():
        return "geloescht"
    if bestellnummer and con.execute("SELECT 1 FROM kb_geloescht WHERE quelle=? AND bestellnummer=? AND unternehmen_id=?",
                                     (quelle, bestellnummer, uid)).fetchone():
        return "geloescht"
    if con.execute("SELECT 1 FROM kb_bestellungen WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, uid)).fetchone():
        return "vorhanden"
    if bestellnummer and con.execute("SELECT 1 FROM kb_bestellungen WHERE quelle=? AND bestellnummer=? AND unternehmen_id=?",
                                     (quelle, bestellnummer, uid)).fetchone():
        return "vorhanden"
    if nachgebaut and daten:
        # Von der Webseite nachgebaute Daten (nie übertragen): zusätzlich auf dieselbe Bestellung unter anderer Kennung prüfen
        mail = str(daten.get("kunde_email") or "").strip().lower()
        abhol = KB._iso_datum(daten.get("abholdatum")) if KB else ""
        summe = KB._zahl(daten.get("summe")) if KB else 0
        if mail and con.execute("""SELECT 1 FROM kb_bestellungen WHERE quelle=? AND unternehmen_id=? AND lower(COALESCE(kunde_email,''))=?
                                   AND COALESCE(abholdatum,'')=? AND abs(summe-?)<0.01""", (quelle, uid, mail, abhol or "", summe)).fetchone():
            return "vorhanden"
    return "fehlt"


def _fassung(daten):
    """Inhalt ohne Unterlagen und eigene Kennzeichen, zum Vergleichen zweier Fassungen."""
    return {k: v for k, v in (daten or {}).items() if k not in ("dokumente", "abgleich_nachgebaut")}


def geaenderte_fassung(con, uid, quelle, fremd_id, daten):
    """True, wenn der Vorgang unter genau dieser Kennung vorhanden ist und die Webseite einen anderen Inhalt liefert."""
    z = con.execute("SELECT rohdaten FROM kb_bestellungen WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, uid)).fetchone()
    if not z or not daten:
        return False
    try:
        alt = json.loads(z["rohdaten"] or "{}")
    except ValueError:
        return True
    return _fassung(alt if isinstance(alt, dict) else {}) != _fassung(daten)


# ------------------------------------------------------------------ Zustand und Läufe

def _zustand(con, uid):
    z = con.execute("SELECT * FROM kb_abgleich_zustand WHERE unternehmen_id=?", (uid,)).fetchone()
    if not z:
        con.execute("INSERT OR IGNORE INTO kb_abgleich_zustand (unternehmen_id) VALUES (?)", (uid,))
        z = con.execute("SELECT * FROM kb_abgleich_zustand WHERE unternehmen_id=?", (uid,)).fetchone()
    return dict(z)


def zustand(uid=None):
    uid = uid or _uid()
    con = _con()
    try:
        # nur lesen: die Seite darf nie an einer gerade belegten Datenbank scheitern
        z = con.execute("SELECT * FROM kb_abgleich_zustand WHERE unternehmen_id=?", (uid,)).fetchone()
        if z:
            z = dict(z)
        else:
            try:
                with dbk.transaktion(con):
                    z = _zustand(con, uid)
            except Exception:
                z = {"unternehmen_id": uid, "letzte_erfolgreiche": None, "abgedeckt_ab": None, "fehlversuche": 0, "naechster_versuch": None,
                     "letzter_fehler": None, "letzter_versuch": None, "webseite_arten": None, "webseite_stand": None}
        z["puffer"] = len(_pufferdateien())
        z["eingerichtet"] = eingerichtet()
        z["automatik_minuten"] = automatik_minuten()
        z["laeuft"] = _lauf_sperre.locked()
        return z
    finally:
        con.close()


def laeufe(uid=None, grenze=10):
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT * FROM kb_abgleich_laeufe WHERE unternehmen_id=? ORDER BY id DESC LIMIT ?",
                                             (uid or _uid(), grenze)).fetchall()]
    finally:
        con.close()


def lauf(lauf_id):
    con = _con()
    try:
        z = con.execute("SELECT * FROM kb_abgleich_laeufe WHERE id=? AND unternehmen_id=?", (lauf_id, _uid())).fetchone()
        return dict(z) if z else None
    finally:
        con.close()


def _uid():
    try:
        return int(KB.UNTERNEHMEN()) if KB else 1
    except Exception:
        return 1


def _lauf_anlegen(uid, art, von, bis, arten, wer):
    con = _con()
    try:
        with dbk.transaktion(con):
            cur = con.execute("INSERT INTO kb_abgleich_laeufe (unternehmen_id, art, von, bis, arten, gestartet_am, status, gestartet_von) VALUES (?,?,?,?,?,?,?,?)",
                              (uid, art, von or "", bis or "", ",".join(arten or []), zeitstempel(), "laeuft", wer or ""))
            return cur.lastrowid
    finally:
        con.close()


def _lauf_zwischenstand(lauf_id, z):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE kb_abgleich_laeufe SET neu=?, vorhanden=?, geloescht=?, fehlgeschlagen=?, geprueft=?, seiten=? WHERE id=?",
                        (z["neu"], z["vorhanden"], z["geloescht"], z["fehlgeschlagen"], z["geprueft"], z["seiten"], lauf_id))
    finally:
        con.close()


def _lauf_beenden(lauf_id, uid, z, status, meldung, erfolgreich_ab=None):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("""UPDATE kb_abgleich_laeufe SET beendet_am=?, status=?, neu=?, vorhanden=?, geloescht=?, fehlgeschlagen=?,
                           geprueft=?, seiten=?, meldung=?, fehlerliste=? WHERE id=?""",
                        (zeitstempel(), status, z["neu"], z["vorhanden"], z["geloescht"], z["fehlgeschlagen"], z["geprueft"],
                         z["seiten"], (meldung or "")[:500], json.dumps(z["fehler"][:50], ensure_ascii=False), lauf_id))
            _zustand(con, uid)
            if status == "erfolgreich":
                con.execute("UPDATE kb_abgleich_zustand SET letzte_erfolgreiche=?, fehlversuche=0, naechster_versuch=NULL, letzter_fehler=NULL, letzter_versuch=? WHERE unternehmen_id=?",
                            (zeitstempel(), zeitstempel(), uid))
                if erfolgreich_ab:
                    con.execute("UPDATE kb_abgleich_zustand SET abgedeckt_ab=? WHERE unternehmen_id=?", (erfolgreich_ab, uid))
            else:
                alt = _zustand(con, uid)
                n = int(alt.get("fehlversuche") or 0) + 1
                warten = min(2 ** min(n, 10), WARTEN_MAX_MINUTEN)       # 2, 4, 8 … höchstens 60 Minuten
                con.execute("UPDATE kb_abgleich_zustand SET fehlversuche=?, naechster_versuch=?, letzter_fehler=?, letzter_versuch=? WHERE unternehmen_id=?",
                            (n, zeitstempel(jetzt() + timedelta(minutes=warten)), (meldung or "")[:300], zeitstempel(), uid))
    finally:
        con.close()


def webseite_merken(uid, arten, stand):
    con = _con()
    try:
        with dbk.transaktion(con):
            _zustand(con, uid)
            con.execute("UPDATE kb_abgleich_zustand SET webseite_arten=?, webseite_stand=? WHERE unternehmen_id=?",
                        (json.dumps(arten or [], ensure_ascii=False)[:4000], str(stand or "")[:200], uid))
    finally:
        con.close()


# ------------------------------------------------------------------ Ein Eintrag

def _eintrag_uebernehmen(eintrag, uid, arten, wie, zaehler, bestaetigen):
    """Prüft einen Eintrag der Webseite und legt ihn an, wenn er fehlt. Eine noch unbestätigte Änderung eines vorhandenen
    Vorgangs wird übernommen (in der Verwaltung bearbeitete Aufträge schützt ``kb.aufnehmen``)."""
    fassung = str(eintrag.get("stand") or "")

    def bestaetigt(ergebnis):
        e = {"quelle": quelle, "fremd_id": fremd_id, "ergebnis": ergebnis}
        if fassung:
            e["stand"] = fassung        # die Webseite hakt nur genau diese Fassung ab
        bestaetigen.append(e)

    quelle = str(eintrag.get("quelle") or "webshop").strip() or "webshop"
    fremd_id = str(eintrag.get("fremd_id") or "").strip()
    nummer = str(eintrag.get("bestellnummer") or "").strip()
    if not fremd_id:
        zaehler["fehlgeschlagen"] += 1
        zaehler["fehler"].append({"quelle": quelle, "nummer": nummer, "grund": "ohne Kennung"})
        return
    daten = eintrag.get("daten") if isinstance(eintrag.get("daten"), dict) else None
    nachgebaut = eintrag.get("herkunft") == "nachgebaut"
    if arten:
        art = art_von(dict(daten or {}, quelle=quelle) if daten else {"quelle": quelle, "bestellart": eintrag.get("bestellart")})
        if eintrag.get("bestellart") in ARTEN_NAMEN:
            art = eintrag["bestellart"]
        if art not in arten:
            return
    zaehler["geprueft"] += 1
    con = _con()
    try:
        stand = zustand_von(con, uid, quelle, fremd_id, nummer, daten, nachgebaut)
        geaendert = (stand == "vorhanden" and not nachgebaut and eintrag.get("status_webseite") in ("offen", "abgelehnt")
                     and geaenderte_fassung(con, uid, quelle, fremd_id, daten))
    finally:
        con.close()
    if stand == "geloescht":
        zaehler["geloescht"] += 1
        bestaetigt("geloescht")
        return
    if stand == "vorhanden" and not geaendert:
        zaehler["vorhanden"] += 1
        bestaetigt("vorhanden")
        return
    try:
        if eintrag.get("hat_dokumente") or daten is None:
            # Vollständige Sendung einzeln holen (mit Unterlagen): so bleibt jede Antwort klein
            einzel = _anfrage("GET", "eintrag", {"quelle": quelle, "fremd_id": fremd_id}, grenze=MAX_ANTWORT_EINTRAG)
            daten = einzel.get("daten") if isinstance(einzel.get("daten"), dict) else None
            nachgebaut = einzel.get("herkunft") == "nachgebaut"
            fassung = str(einzel.get("stand") or "")
        if not daten:
            raise AbgleichFehler("Die Webseite lieferte keine Bestelldaten.")
        if str(daten.get("fremd_id") or daten.get("bestellnummer") or "").strip() != fremd_id:
            raise AbgleichFehler("Kennung der Bestelldaten passt nicht zum Eintrag.")
        daten = dict(daten)
        daten.setdefault("quelle", quelle)
        if nachgebaut:
            daten["abgleich_nachgebaut"] = True
        ok, meldung, bid, neu = H["verarbeiten"](daten, wie)
        if not ok:
            raise AbgleichFehler(meldung or "nicht gespeichert")
        if neu:
            zaehler["neu"] += 1
            zaehler["neue_ids"].append(bid)
            bestaetigt("neu")
        elif bid is None:          # inzwischen gelöscht
            zaehler["geloescht"] += 1
            bestaetigt("geloescht")
        else:
            zaehler["vorhanden"] += 1
            bestaetigt("vorhanden")
    except AbgleichFehler as f:
        zaehler["fehlgeschlagen"] += 1
        zaehler["fehler"].append({"quelle": quelle, "nummer": nummer or fremd_id, "grund": str(f)[:200]})
    except Exception as f:      # ein kaputter Eintrag hält den Rest nicht auf
        zaehler["fehlgeschlagen"] += 1
        zaehler["fehler"].append({"quelle": quelle, "nummer": nummer or fremd_id, "grund": type(f).__name__})


def _bestaetigen(liste):
    """Teilt der Webseite mit, welche Sendungen sicher angekommen sind. Fehler hier sind unkritisch (nächster Lauf wiederholt)."""
    for i in range(0, len(liste), 50):
        try:
            _anfrage("POST", "bestaetigen", rumpf={"eintraege": liste[i:i + 50]})
        except AbgleichFehler as f:
            print("Bestellabgleich: Bestätigung an die Webseite nicht möglich:", f, flush=True)
            return False
    return True


# ------------------------------------------------------------------ Ein Lauf

def abgleichen(von=None, bis=None, arten=None, art="manuell", wer="", lauf_id=None, offen=True):
    """Führt einen Abgleich aus. ``von``/``bis`` als JJJJ-MM-TT (Bestelldatum). Gibt die Zählwerte zurück.

    ``offen``: zusätzlich alle Sendungen holen, die die Webseite noch als unbestätigt führt – gleich wie alt."""
    uid = _uid()
    arten = [a for a in (arten or []) if a]
    if not _lauf_sperre.acquire(blocking=False):
        raise AbgleichFehler("Es läuft bereits ein Abgleich. Bitte kurz warten.")
    zaehler = {"neu": 0, "vorhanden": 0, "geloescht": 0, "fehlgeschlagen": 0, "geprueft": 0, "seiten": 0, "fehler": [], "neue_ids": []}
    lauf_id = lauf_id or _lauf_anlegen(uid, art, von, bis, arten, wer)
    status, meldung = "erfolgreich", ""
    try:
        puffer_verarbeiten()
        try:
            info = _anfrage("GET", "status")
            webseite_merken(uid, info.get("bestellarten") or [], info.get("version") or "")
        except AbgleichFehler:
            raise
        modi = []
        if offen:
            modi.append({"modus": "offen"})
        if von or bis:
            modi.append({"modus": "zeitraum", "von": von or "", "bis": bis or ""})
        for modus in modi:
            seite, nach = 1, 0
            while True:
                if modus["modus"] == "offen":
                    # alle unbestätigten Sendungen, gleich wie alt – fortlaufend nach Zeilennummer, damit nichts übersprungen wird
                    antwort = _anfrage("GET", "bestellungen", {"modus": "offen", "nach": nach, "pro_seite": PRO_SEITE})
                else:
                    antwort = _anfrage("GET", "bestellungen", dict(modus, seite=seite, pro_seite=PRO_SEITE))
                zaehler["seiten"] += 1
                bestaetigen = []
                eintraege = [e for e in (antwort.get("eintraege") or [])[:PRO_SEITE * 3] if isinstance(e, dict)]
                for eintrag in eintraege:
                    _eintrag_uebernehmen(eintrag, uid, None if modus["modus"] == "offen" else arten, art, zaehler, bestaetigen)
                if bestaetigen:
                    _bestaetigen(bestaetigen)
                if lauf_id:
                    _lauf_zwischenstand(lauf_id, zaehler)
                if modus["modus"] == "offen":
                    zeilen = [int(e.get("zeile") or 0) for e in eintraege]
                    if not eintraege or max(zeilen) <= nach or zaehler["seiten"] > 5000:
                        break
                    nach = max(zeilen)
                else:
                    if seite >= int(antwort.get("seiten") or 1) or seite >= 2000:
                        break
                    seite += 1
                time.sleep(PAUSE_ZWISCHEN_SEITEN)
        if zaehler["fehlgeschlagen"]:
            status = "teilweise"
            meldung = f"{zaehler['fehlgeschlagen']} Übertragung(en) fehlgeschlagen – sie werden beim nächsten Lauf erneut versucht."
    except AbgleichFehler as f:
        status, meldung = "fehlgeschlagen", str(f)
    except Exception as f:
        status, meldung = "fehlgeschlagen", f"Unerwarteter Fehler ({type(f).__name__})."
        print("Bestellabgleich: unerwarteter Fehler:", repr(f), flush=True)
    finally:
        try:
            _lauf_beenden(lauf_id, uid, zaehler, status, meldung, erfolgreich_ab=von if status == "erfolgreich" else None)
        finally:
            _lauf_sperre.release()
    if zaehler["neu"] and H.get("melden"):
        try:
            H["melden"](zaehler["neue_ids"], art)
        except Exception as f:
            print("Bestellabgleich: Meldung nicht möglich:", type(f).__name__, flush=True)
    zaehler.update({"status": status, "meldung": meldung, "lauf_id": lauf_id})
    return zaehler


def im_hintergrund_starten(von, bis, arten, wer):
    """Für den Knopf: legt den Lauf an und arbeitet nebenher, damit die Seite sofort antwortet. -> lauf_id"""
    if _lauf_sperre.locked():
        raise AbgleichFehler("Es läuft bereits ein Abgleich. Bitte kurz warten.")
    uid = _uid()
    lauf_id = _lauf_anlegen(uid, "manuell", von, bis, arten, wer)

    def arbeit():
        try:
            with H["unternehmen_kontext"](uid):
                abgleichen(von, bis, arten, "manuell", wer, lauf_id=lauf_id, offen=True)
        except AbgleichFehler as f:
            _lauf_beenden(lauf_id, uid, {"neu": 0, "vorhanden": 0, "geloescht": 0, "fehlgeschlagen": 0, "geprueft": 0, "seiten": 0, "fehler": []},
                          "fehlgeschlagen", str(f))
        except Exception as f:
            print("Bestellabgleich (Knopf):", repr(f), flush=True)
    threading.Thread(target=arbeit, name="bestellabgleich-knopf", daemon=True).start()
    return lauf_id


# ------------------------------------------------------------------ Automatik

def automatisch_einmal(neustart=False):
    """Ein automatischer Lauf: alle unbestätigten Sendungen + Zeitfenster seit der letzten erfolgreichen Synchronisierung."""
    if not eingerichtet():
        return None
    uid = _uid()
    z = zustand(uid)
    if not neustart and z.get("naechster_versuch") and z["naechster_versuch"] > zeitstempel():
        return None       # nach Fehlern wird gewartet (2, 4, 8 … 60 Minuten), damit kein Server zusätzlich belastet wird
    if z.get("letzte_erfolgreiche"):
        start = datetime.strptime(z["letzte_erfolgreiche"][:10], "%Y-%m-%d") - timedelta(days=RUECKBLICK_TAGE)
    else:
        start = jetzt() - timedelta(days=ERSTER_RUECKBLICK_TAGE)
    von, bis = start.strftime("%Y-%m-%d"), (jetzt() + timedelta(days=1)).strftime("%Y-%m-%d")
    try:
        return abgleichen(von, bis, None, "neustart" if neustart else "automatisch", "System")
    except AbgleichFehler:
        return None       # läuft schon (zum Beispiel von Hand)


def automatik_starten():
    """Ein Hilfsfaden; harmlos mehrfach aufrufbar. Erster Lauf kurz nach dem Start (holt alles nach, was während eines Ausfalls kam)."""
    if _automatik["thread"] and _automatik["thread"].is_alive():
        return
    _automatik["stop"] = False

    def _sek(name, standard):
        try:
            return max(1, int(os.environ.get(name) or standard))
        except ValueError:
            return standard

    def schleife():
        time.sleep(_sek("OP_ABGLEICH_START_SEKUNDEN", START_VERZOEGERUNG))
        erster = True
        while not _automatik["stop"]:
            minuten = automatik_minuten()
            try:
                puffer_verarbeiten()
                if minuten > 0 or erster:
                    with H["unternehmen_kontext"](H["stamm"]()):
                        automatisch_einmal(neustart=erster)
            except Exception as f:      # der Hilfsfaden darf nie sterben
                print("Bestellabgleich: automatischer Lauf:", type(f).__name__, str(f)[:200] if isinstance(f, sqlite3.Error) else "", flush=True)
            erster = False
            takt = os.environ.get("OP_ABGLEICH_TAKT_SEKUNDEN")          # nur für Tests (Zeitraffer)
            time.sleep(_sek("OP_ABGLEICH_TAKT_SEKUNDEN", 60) if takt else (60 * max(minuten, 5) if minuten > 0 else 300))
    t = threading.Thread(target=schleife, name="bestellabgleich", daemon=True)
    _automatik["thread"] = t
    t.start()


# ------------------------------------------------------------------ Eingangspuffer (Datei, unabhängig von der Datenbank)

def eingang_ordner():
    return os.path.join(DATEN or ".", "eingang")


def _pufferdateien():
    try:
        return sorted(n for n in os.listdir(eingang_ordner()) if n.endswith(".json"))
    except FileNotFoundError:
        return []


def puffern(rohdaten, signatur):
    """Legt eine bereits geprüfte Sendung dauerhaft ab (atomar, nur für den Dienst lesbar). -> Dateiname"""
    os.makedirs(eingang_ordner(), mode=0o700, exist_ok=True)
    name = f"{int(time.time() * 1000)}-{secrets.token_hex(6)}.json"
    ziel = os.path.join(eingang_ordner(), name)
    tmp = ziel + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"signatur": signatur, "rohdaten": rohdaten.decode("utf-8", errors="replace"), "empfangen": zeitstempel(),
                   "empfangen_uhr": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "versuche": 0}, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ziel)
    return name


def puffer_verarbeiten(grenze=20):
    """Verarbeitet abgelegte Sendungen. Erfolgreiche Dateien werden entfernt, fehlerhafte bleiben (mit Zähler)."""
    erledigt = 0
    for name in _pufferdateien()[:grenze]:
        pfad = os.path.join(eingang_ordner(), name)
        try:
            with open(pfad, encoding="utf-8") as f:
                eintrag = json.load(f)
        except Exception:
            continue
        roh = (eintrag.get("rohdaten") or "").encode("utf-8")
        if not KB.signatur_pruefen(roh, eintrag.get("signatur") or ""):
            _puffer_merken(pfad, eintrag, "Unterschrift ungültig")
            continue
        try:
            daten = json.loads(roh.decode("utf-8"))
            with H["unternehmen_kontext"](H["stamm"]()):
                if _puffer_ueberholt(daten, eintrag.get("empfangen_uhr")):
                    os.remove(pfad)          # inzwischen kam eine neuere Fassung direkt an
                    erledigt += 1
                    continue
                ok, meldung, _bid, _neu = H["verarbeiten"](daten, "puffer")
        except Exception as f:
            _puffer_merken(pfad, eintrag, type(f).__name__)
            continue
        if ok:
            os.remove(pfad)
            erledigt += 1
        else:
            _puffer_merken(pfad, eintrag, (meldung or "abgelehnt")[:120])
    return erledigt


def _puffer_ueberholt(daten, empfangen):
    """True, wenn der Vorgang nach dem Zwischenspeichern schon neuer gespeichert wurde (gleiche Uhr wie ``geaendert_am``)."""
    if not empfangen or not isinstance(daten, dict):
        return False
    quelle = str(daten.get("quelle") or "").strip() or "webshop"
    fremd_id = str(daten.get("fremd_id") or daten.get("bestellnummer") or "").strip()
    con = _con()
    try:
        z = con.execute("SELECT geaendert_am FROM kb_bestellungen WHERE quelle=? AND fremd_id=? AND unternehmen_id=?", (quelle, fremd_id, _uid())).fetchone()
    finally:
        con.close()
    return bool(z and str(z["geaendert_am"] or "") > empfangen)


def _puffer_merken(pfad, eintrag, grund):
    eintrag["versuche"] = int(eintrag.get("versuche") or 0) + 1
    eintrag["letzter_fehler"] = grund
    tmp = pfad + ".tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(eintrag, f)
        os.replace(tmp, pfad)
    except OSError:
        pass
