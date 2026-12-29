#!/usr/bin/env python3
"""Zugang, Sitzungen und Schutz für die OPA PETERS Zentrale.

Hier liegt alles, was in AP01 als Sicherheitsbefund aufgefallen ist:

* **Passwörter und PINs** werden mit PBKDF2 gespeichert, nicht mit einem
  einfachen SHA-256 und nicht im Klartext (Befunde S1 und S4). Alte Hashes und
  Klartextpasswörter werden beim ersten erfolgreichen Anmelden still
  umgestellt, damit niemand ein neues Passwort braucht.
* **Sitzungen** liegen in der Datenbank, mit Ablauf und Widerruf. Das alte
  Admin-Cookie war ein fester Wert, der nie ablief und nach dem Abmelden
  weitergalt (Befund S3).
* **CSRF-Schutz**: jede ändernde Anfrage muss ein Formular-Merkmal oder eine
  gleiche Herkunft nachweisen (Befund S6).
* **Fehlversuche** werden gezählt und gebremst (Befund S5).
* **Zwei-Faktor-Anmeldung** über eine Authenticator-App, mit
  Wiederherstellungscodes, ohne zusätzliches Paket.
* **Vertrauenswürdige Geräte** und eine **Geräteverwaltung** für die
  Standort-Tablets.
* Ein **Änderungsprotokoll**, das auch die anderen Arbeitspakete nutzen.

Die Tabellen entstehen beim Programmstart selbst und nur additiv.
"""

import sqlite3
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import threading
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import datenbank as dbk

# ---------------------------------------------------------------- Rollen

ROLLEN = [
    ("geschaeftsfuehrung", "Geschäftsführung"),
    ("verwaltung", "Verwaltung / Büro"),
    ("standortleitung", "Standortleitung"),
    ("service", "Standortmitarbeiter / Service"),
    ("produktion", "Produktion"),
    ("buchhaltung", "Rechnungsprüfung"),      # hieß bis 29.12.2026 „Buchhaltung“; der Schlüssel bleibt, damit bestehende Konten und das Zurückrollen funktionieren
]
ROLLEN_SCHLUESSEL = {k for k, _ in ROLLEN}

# Rechte sind bewusst grob: ein Recht je Bereich. Feinere Abweichungen je
# Benutzer werden als Zusatz- oder Entzugsliste gespeichert.
RECHTE = [
    ("unternehmen.verwalten", "Unternehmen anlegen und bearbeiten"),
    ("benutzer.verwalten", "Benutzer und Rollen verwalten"),
    ("sicherung.verwalten", "Datensicherung und Wiederherstellung"),
    ("geraete.verwalten", "Standortgeräte verwalten"),
    ("sortiment.verwalten", "Artikel, Kategorien, Preislisten"),
    ("einkaufspreise.sehen", "Einkaufspreise und Kosten sehen"),
    ("bestellungen.verwalten", "Interne Bestellungen bearbeiten"),
    ("kundenauftraege.verwalten", "Kundenaufträge bearbeiten"),
    ("produktion.verwalten", "Produktionsaufgaben und Kalender"),
    ("inventur.verwalten", "Inventuren anlegen und abschließen"),
    ("kalkulation.verwalten", "Rezepte und Kalkulation"),
    ("buchhaltung.verwalten", "Lieferantenrechnungen prüfen"),      # Schlüssel unverändert (siehe Rolle)
    ("personal.verwalten", "Mitarbeiter und Arbeitszeiten (alt – ersetzt durch die sieben Personalrechte)"),
    ("personal.stammdaten", "Mitarbeiterstammdaten verwalten"),
    ("personal.zeiten", "Arbeitszeiten freigeben und bearbeiten"),
    ("personal.urlaub", "Urlaub und Abwesenheiten verwalten"),
    ("personal.abwesenheit_details", "Vertrauliche Abwesenheitsinformationen (z. B. Krankheit) sehen"),
    ("personal.konten", "Arbeitszeitkonten verwalten"),
    ("personal.lohnvorbereitung", "Monatliche Lohnvorbereitung ansehen"),
    ("personal.export", "Personalexport für den Steuerberater"),
    ("loehne.sehen", "Löhne und Gehälter sehen"),
    ("einstellungen.verwalten", "Einstellungen des Unternehmens"),
]
RECHTE_SCHLUESSEL = {k for k, _ in RECHTE}

# Grundsatz: so wenig Rechte wie nötig.
ROLLEN_RECHTE = {
    "geschaeftsfuehrung": set(RECHTE_SCHLUESSEL),
    "verwaltung": {
        "sortiment.verwalten", "einkaufspreise.sehen", "bestellungen.verwalten",
        "kundenauftraege.verwalten", "produktion.verwalten", "inventur.verwalten",
        "kalkulation.verwalten", "personal.verwalten", "einstellungen.verwalten",
        "geraete.verwalten",
        # AP11: Personal ohne Löhne, Lohnvorbereitung und Export – die Freigabe von Arbeitszeiten berechtigt nie zur Einsicht in Vergütung
        "personal.stammdaten", "personal.zeiten", "personal.urlaub", "personal.abwesenheit_details", "personal.konten",
    },
    "standortleitung": {
        "bestellungen.verwalten", "kundenauftraege.verwalten",
        "inventur.verwalten", "personal.verwalten", "personal.zeiten",
    },
    "service": set(),
    "produktion": {
        "produktion.verwalten", "inventur.verwalten", "bestellungen.verwalten",
    },
    "buchhaltung": {
        "buchhaltung.verwalten", "einkaufspreise.sehen",
    },
}

# ---------------------------------------------------------------- Einstellungen

SITZUNG_STUNDEN = int(os.environ.get("SITZUNG_STUNDEN", "12"))
GERAET_VERTRAUEN_TAGE = int(os.environ.get("GERAET_VERTRAUEN_TAGE", "30"))
VERSUCHE_FENSTER_MIN = 15
VERSUCHE_MAX = 8
PBKDF2_RUNDEN = 210000

_db_pfad = ""
_geheim = ""
_versuche_lock = threading.Lock()


def init(db_pfad, app_secret):
    """Legt die Tabellen an. Mehrfach aufrufbar."""
    global _db_pfad, _geheim
    _db_pfad = db_pfad
    _geheim = app_secret or ""
    con = dbk.verbinden(db_pfad)
    try:
        with dbk.transaktion(con):
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS sich_benutzer (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL DEFAULT '',
                    passwort TEXT NOT NULL DEFAULT '',
                    aktiv INTEGER NOT NULL DEFAULT 1,
                    totp_geheim TEXT NOT NULL DEFAULT '',
                    totp_aktiv INTEGER NOT NULL DEFAULT 0,
                    muss_passwort_wechseln INTEGER NOT NULL DEFAULT 0,
                    erstellt TEXT NOT NULL,
                    letzte_anmeldung TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS sich_benutzer_rollen (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    benutzer_id INTEGER NOT NULL,
                    unternehmen_id INTEGER NOT NULL,
                    rolle TEXT NOT NULL,
                    zusatz TEXT NOT NULL DEFAULT '',
                    entzug TEXT NOT NULL DEFAULT '',
                    UNIQUE(benutzer_id, unternehmen_id)
                );
                CREATE TABLE IF NOT EXISTS sich_sitzungen (
                    id TEXT PRIMARY KEY,
                    art TEXT NOT NULL,
                    benutzer_id INTEGER,
                    standort TEXT NOT NULL DEFAULT '',
                    unternehmen_id INTEGER,
                    geraet_id TEXT NOT NULL DEFAULT '',
                    erstellt TEXT NOT NULL,
                    gesehen TEXT NOT NULL,
                    laeuft_ab TEXT NOT NULL,
                    widerrufen TEXT NOT NULL DEFAULT '',
                    browser TEXT NOT NULL DEFAULT '',
                    zweiter_faktor INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_sitz_benutzer ON sich_sitzungen(benutzer_id);
                CREATE TABLE IF NOT EXISTS sich_geraete (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    art TEXT NOT NULL DEFAULT 'standort',
                    standort TEXT NOT NULL DEFAULT '',
                    unternehmen_id INTEGER,
                    benutzer_id INTEGER,
                    erstellt TEXT NOT NULL,
                    letzte_nutzung TEXT NOT NULL DEFAULT '',
                    gesperrt INTEGER NOT NULL DEFAULT 0,
                    vertrauen_bis TEXT NOT NULL DEFAULT '',
                    browser TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS sich_versuche (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kennung TEXT NOT NULL,
                    art TEXT NOT NULL,
                    zeit TEXT NOT NULL,
                    erfolg INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_versuche ON sich_versuche(kennung, zeit);
                CREATE TABLE IF NOT EXISTS sich_codes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    benutzer_id INTEGER NOT NULL,
                    code TEXT NOT NULL,
                    benutzt TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS sich_protokoll (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    zeit TEXT NOT NULL,
                    wer TEXT NOT NULL DEFAULT '',
                    unternehmen_id INTEGER,
                    bereich TEXT NOT NULL DEFAULT '',
                    objekt TEXT NOT NULL DEFAULT '',
                    was TEXT NOT NULL DEFAULT '',
                    vorher TEXT NOT NULL DEFAULT '',
                    nachher TEXT NOT NULL DEFAULT '',
                    quelle TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_prot_zeit ON sich_protokoll(zeit);
                """
            )
    finally:
        con.close()


def db():
    return dbk.verbinden(_db_pfad)


def _jetzt():
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- Passwörter und PINs

def hashen(klartext):
    """PBKDF2 mit Salz je Eintrag. Format: pbkdf2$runden$salz$hash."""
    if not klartext:
        return ""
    salz = secrets.token_bytes(16)
    roh = hashlib.pbkdf2_hmac("sha256", klartext.encode("utf-8"), salz, PBKDF2_RUNDEN)
    return "pbkdf2${}${}${}".format(
        PBKDF2_RUNDEN, base64.b64encode(salz).decode(), base64.b64encode(roh).decode()
    )


def pruefen(klartext, gespeichert):
    """Prüft ein Passwort oder eine PIN gegen den gespeicherten Wert.

    Versteht drei Formen:

    * ``pbkdf2$...`` – die neue Form
    * ``sha256:...`` – die alte Form aus dem Bestand
    * alles andere – ein Klartextpasswort aus der Zeit vor AP02

    Gibt (richtig, veraltet) zurück. ``veraltet`` heißt: bitte neu hashen.
    """
    gespeichert = str(gespeichert or "")
    if not gespeichert:
        return False, False
    if gespeichert.startswith("pbkdf2$"):
        try:
            _, runden, salz_b64, hash_b64 = gespeichert.split("$", 3)
            roh = hashlib.pbkdf2_hmac(
                "sha256", (klartext or "").encode("utf-8"),
                base64.b64decode(salz_b64), int(runden),
            )
            richtig = hmac.compare_digest(roh, base64.b64decode(hash_b64))
            return richtig, richtig and int(runden) < PBKDF2_RUNDEN
        except (ValueError, TypeError):
            return False, False
    if gespeichert.startswith("sha256:"):
        alt = "sha256:" + hashlib.sha256(
            b"opa-peters-pin:" + (klartext or "").encode("utf-8")
        ).hexdigest()
        richtig = hmac.compare_digest(alt, gespeichert)
        return richtig, richtig
    richtig = hmac.compare_digest((klartext or ""), gespeichert)
    return richtig, richtig


def ist_gehasht(wert):
    return str(wert or "").startswith(("pbkdf2$", "sha256:"))


# ---------------------------------------------------------------- Fehlversuche

def versuch_merken(kennung, art, erfolg):
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO sich_versuche (kennung, art, zeit, erfolg) VALUES (?,?,?,?)",
                (str(kennung)[:120], art, _jetzt(), 1 if erfolg else 0),
            )
            grenze = (datetime.now() - timedelta(days=14)).isoformat(timespec="seconds")
            con.execute("DELETE FROM sich_versuche WHERE zeit < ?", (grenze,))
    finally:
        con.close()


def gebremst(kennung):
    """Wie lange diese Kennung warten muss, in Sekunden. 0 = darf sofort.

    Nach acht Fehlversuchen in einer Viertelstunde wird gebremst, und zwar
    zunehmend. Erfolgreiche Anmeldungen setzen den Zähler zurück.
    """
    seit = (datetime.now() - timedelta(minutes=VERSUCHE_FENSTER_MIN)).isoformat(timespec="seconds")
    con = db()
    try:
        zeilen = con.execute(
            "SELECT erfolg, zeit FROM sich_versuche WHERE kennung=? AND zeit >= ? ORDER BY zeit DESC",
            (str(kennung)[:120], seit),
        ).fetchall()
    finally:
        con.close()
    fehl = 0
    for zeile in zeilen:
        if zeile["erfolg"]:
            break
        fehl += 1
    if fehl < VERSUCHE_MAX:
        return 0
    letzter = zeilen[0]["zeit"] if zeilen else seit
    try:
        vergangen = (datetime.now() - datetime.fromisoformat(letzter)).total_seconds()
    except ValueError:
        vergangen = 0
    wartezeit = min(900, 30 * (2 ** min(fehl - VERSUCHE_MAX, 5)))
    return max(0, int(wartezeit - vergangen))


# ---------------------------------------------------------------- Sitzungen

def sitzung_anlegen(art, benutzer_id=None, standort="", unternehmen_id=None,
                    geraet_id="", browser="", zweiter_faktor=False, stunden=None):
    kennung = secrets.token_urlsafe(32)
    laeuft_ab = (
        datetime.now() + timedelta(hours=stunden or SITZUNG_STUNDEN)
    ).isoformat(timespec="seconds")
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO sich_sitzungen (id, art, benutzer_id, standort, unternehmen_id,"
                " geraet_id, erstellt, gesehen, laeuft_ab, browser, zweiter_faktor)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (kennung, art, benutzer_id, standort or "", unternehmen_id,
                 geraet_id or "", _jetzt(), _jetzt(), laeuft_ab,
                 str(browser or "")[:200], 1 if zweiter_faktor else 0),
            )
    finally:
        con.close()
    return kennung


def sitzung(kennung):
    """Die gültige Sitzung zu einem Cookie, oder None.

    Prüft Ablauf und Widerruf. Eine widerrufene oder abgelaufene Sitzung gilt
    nicht mehr – anders als das alte feste Admin-Cookie.
    """
    if not kennung:
        return None
    con = db()
    try:
        zeile = con.execute("SELECT * FROM sich_sitzungen WHERE id=?", (kennung,)).fetchone()
        if not zeile or zeile["widerrufen"] or zeile["laeuft_ab"] <= _jetzt():
            return None
        # AP13: Sitzung eines abgeschalteten Kontos gilt sofort nicht mehr (auch wenn sie nicht widerrufen wurde)
        if zeile["benutzer_id"]:
            person = con.execute("SELECT aktiv FROM sich_benutzer WHERE id=?", (zeile["benutzer_id"],)).fetchone()
            if person is not None and not person["aktiv"]:
                return None
        if zeile["geraet_id"]:
            geraet = con.execute(
                "SELECT gesperrt FROM sich_geraete WHERE id=?", (zeile["geraet_id"],)
            ).fetchone()
            if geraet and geraet["gesperrt"]:
                return None
        # „Zuletzt gesehen“ ist nur eine Anzeige: höchstens einmal je Minute schreiben und nie eine Anfrage daran scheitern lassen,
        # wenn die Datenbank gerade durch einen langen Schreibvorgang belegt ist (AP09-Nachbesserung, Befund „database is locked“).
        jetzt = _jetzt()
        if (zeile["gesehen"] or "")[:16] != jetzt[:16]:
            try:
                con.execute("UPDATE sich_sitzungen SET gesehen=? WHERE id=?", (jetzt, kennung))
                con.commit()
            except sqlite3.OperationalError:
                pass
        return dict(zeile)
    finally:
        con.close()


def sitzung_widerrufen(kennung):
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "UPDATE sich_sitzungen SET widerrufen=? WHERE id=? AND widerrufen=''",
                (_jetzt(), kennung),
            )
    finally:
        con.close()


def sitzungen_widerrufen(benutzer_id=None, standort=None, ausser=None):
    """Alle Sitzungen eines Benutzers oder eines Standorts beenden."""
    con = db()
    try:
        with dbk.transaktion(con):
            if benutzer_id is not None:
                con.execute(
                    "UPDATE sich_sitzungen SET widerrufen=? WHERE benutzer_id=? AND widerrufen=''"
                    + (" AND id<>?" if ausser else ""),
                    ((_jetzt(), benutzer_id, ausser) if ausser else (_jetzt(), benutzer_id)),
                )
            if standort is not None:
                con.execute(
                    "UPDATE sich_sitzungen SET widerrufen=? WHERE standort=? AND widerrufen=''",
                    (_jetzt(), standort),
                )
    finally:
        con.close()


def sitzungen(benutzer_id=None, nur_offene=True):
    con = db()
    try:
        bedingungen, werte = [], []
        if benutzer_id is not None:
            bedingungen.append("benutzer_id=?")
            werte.append(benutzer_id)
        if nur_offene:
            bedingungen.append("widerrufen=''")
            bedingungen.append("laeuft_ab > ?")
            werte.append(_jetzt())
        wo = (" WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
        return [dict(z) for z in con.execute(
            f"SELECT * FROM sich_sitzungen{wo} ORDER BY gesehen DESC LIMIT 200", werte
        )]
    finally:
        con.close()


def sitzungen_aufraeumen():
    grenze = (datetime.now() - timedelta(days=30)).isoformat(timespec="seconds")
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute("DELETE FROM sich_sitzungen WHERE laeuft_ab < ?", (grenze,))
    finally:
        con.close()


# ---------------------------------------------------------------- CSRF

def formular_merkmal(sitzungs_id):
    """Das Merkmal, das jedes ändernde Formular mitschickt."""
    roh = hmac.new(
        _geheim.encode("utf-8"), f"csrf:{sitzungs_id or 'ohne'}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return roh[:40]


FORMULAR_FELD = "op_merkmal"
_form_auf = re.compile(r"<form\b[^>]*>", re.I)


def formulare_stempeln(html_text, sitzungs_id):
    """Setzt das Merkmal in jedes POST-Formular der Seite.

    So bekommen alle vorhandenen Formulare den Schutz, ohne dass 130 Seiten
    einzeln angefasst werden müssen.
    """
    merkmal = formular_merkmal(sitzungs_id)
    feld = f'<input type="hidden" name="{FORMULAR_FELD}" value="{merkmal}">'

    def ersetzen(treffer):
        auf = treffer.group(0)
        if 'method="post"' not in auf.lower() and "method='post'" not in auf.lower():
            return auf
        if FORMULAR_FELD in auf:
            return auf
        return auf + feld

    return _form_auf.sub(ersetzen, html_text)


def herkunft_von_adresse(adresse):
    """Macht aus einer Adresse die Herkunft: ``schema://name[:port]``.

    ``https://bestellung.opapeters.de/irgendwas`` wird zu
    ``https://bestellung.opapeters.de``. Standard-Ports fallen weg, Groß- und
    Kleinschreibung auch. Ohne Schema wird ``https`` angenommen. Gibt ``""``
    zurück, wenn daraus keine brauchbare Herkunft wird.
    """
    adresse = str(adresse or "").strip()
    if not adresse:
        return ""
    if "://" not in adresse:
        adresse = "https://" + adresse
    teil = urlparse(adresse)
    if teil.scheme not in ("http", "https") or not teil.hostname:
        return ""
    try:
        port = teil.port
    except ValueError:
        return ""
    name = teil.hostname.lower()
    if ":" in name:
        name = "[" + name + "]"
    standard = 443 if teil.scheme == "https" else 80
    if port and port != standard:
        name = f"{name}:{port}"
    return f"{teil.scheme}://{name}"


def herkunft_der_anfrage(kopfzeilen):
    """Die Herkunft laut Origin- oder Referer-Kopf: ``""`` = keine Angabe,
    ``"null"`` = ausdrücklich undurchsichtig (zum Beispiel aus einem Frame)."""
    for name in ("Origin", "Referer"):
        wert = (kopfzeilen.get(name) or "").strip()
        if not wert:
            continue
        if wert == "null":
            return "null"
        herkunft = herkunft_von_adresse(wert)
        if herkunft:
            return herkunft
    return ""


def csrf_pruefen(formularwert, kopfzeilen, vertraute_adresse, sitzungs_id, inhaltstyp=""):
    """Ist diese ändernde Anfrage glaubhaft von unserer eigenen Seite?

    ``vertraute_adresse`` ist die ausdrücklich konfigurierte öffentliche
    Adresse des Servers (``PUBLIC_BASE_URL``). Nur mit ihr wird die Herkunft
    verglichen. Es wird **nichts** aus dem Host-Kopf der Anfrage abgeleitet:
    hinter einem Webserver steht dort oft eine interne Adresse, und ein
    Vergleich damit würde entweder alle Anmeldungen abweisen oder, um das zu
    verhindern, eine Ausnahme brauchen. Beides ist schlechter als eine
    ausdrückliche Einstellung.

    Mit konfigurierter Adresse:
      * eine andere Herkunft wird immer abgewiesen, auch mit gültigem Merkmal,
      * die eigene Herkunft genügt,
      * ohne Herkunftsangabe zählt allein das Merkmal.

    Ohne konfigurierte Adresse gibt es keinen Herkunftsvergleich. Dann gilt
    für Formulare **nur** das Merkmal, das an die Sitzung gebunden ist und das
    eine fremde Seite nicht kennen kann. Das ist sicher, aber der Betreiber
    wird in der Verwaltung darauf hingewiesen, die Adresse zu setzen.
    """
    herkunft = herkunft_der_anfrage(kopfzeilen)
    if herkunft == "null":
        return False, "Die Anfrage kam aus einem undurchsichtigen Zusammenhang."
    merkmal_gueltig = bool(formularwert) and hmac.compare_digest(
        str(formularwert), formular_merkmal(sitzungs_id)
    )
    if vertraute_adresse:
        if herkunft and herkunft != vertraute_adresse:
            return False, "Die Anfrage kam von einer anderen Seite."
        if herkunft == vertraute_adresse or merkmal_gueltig:
            return True, ""
        return False, "Der Anfrage fehlt das Sicherheitsmerkmal. Bitte die Seite neu laden."
    if merkmal_gueltig:
        return True, ""
    if str(inhaltstyp or "").startswith("application/json"):
        # Ein JSON-Aufruf mit Anmelde-Cookie aus einer fremden Seite scheitert
        # schon im Browser: er verlangt eine Vorabfrage, die dieser Server
        # fremden Herkunften nicht erlaubt.
        return True, ""
    return False, "Der Anfrage fehlt das Sicherheitsmerkmal. Bitte die Seite neu laden."


# ---------------------------------------------------------------- Zwei-Faktor

def totp_geheim_neu():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(geheim, zeitschritt=None):
    schluessel = base64.b32decode(geheim + "=" * (-len(geheim) % 8), casefold=True)
    schritt = int(time.time() // 30) if zeitschritt is None else zeitschritt
    roh = hmac.new(schluessel, struct.pack(">Q", schritt), hashlib.sha1).digest()
    versatz = roh[-1] & 0x0F
    zahl = struct.unpack(">I", roh[versatz:versatz + 4])[0] & 0x7FFFFFFF
    return f"{zahl % 1000000:06d}"


def totp_pruefen(geheim, eingabe, toleranz=1):
    """Prüft einen Code aus der Authenticator-App, mit einem Schritt Toleranz."""
    eingabe = re.sub(r"\D", "", str(eingabe or ""))
    if len(eingabe) != 6 or not geheim:
        return False
    jetzt = int(time.time() // 30)
    for versatz in range(-toleranz, toleranz + 1):
        if hmac.compare_digest(totp_code(geheim, jetzt + versatz), eingabe):
            return True
    return False


def totp_einrichtungs_adresse(geheim, email, firma="OPA PETERS Zentrale"):
    from urllib.parse import quote
    return (
        f"otpauth://totp/{quote(firma)}:{quote(email)}"
        f"?secret={geheim}&issuer={quote(firma)}&digits=6&period=30"
    )


def codes_neu(benutzer_id, anzahl=10):
    """Wiederherstellungscodes erzeugen. Der Klartext wird nur hier gezeigt."""
    codes = ["-".join(secrets.token_hex(2) for _ in range(3)) for _ in range(anzahl)]
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute("DELETE FROM sich_codes WHERE benutzer_id=?", (benutzer_id,))
            for code in codes:
                con.execute(
                    "INSERT INTO sich_codes (benutzer_id, code) VALUES (?,?)",
                    (benutzer_id, hashen(code)),
                )
    finally:
        con.close()
    return codes


def code_einloesen(benutzer_id, eingabe):
    eingabe = str(eingabe or "").strip().lower()
    if not eingabe:
        return False
    con = db()
    try:
        for zeile in con.execute(
            "SELECT id, code FROM sich_codes WHERE benutzer_id=? AND benutzt=''",
            (benutzer_id,),
        ).fetchall():
            richtig, _ = pruefen(eingabe, zeile["code"])
            if richtig:
                with dbk.transaktion(con):
                    con.execute(
                        "UPDATE sich_codes SET benutzt=? WHERE id=?", (_jetzt(), zeile["id"])
                    )
                return True
        return False
    finally:
        con.close()


def codes_offen(benutzer_id):
    con = db()
    try:
        return int(con.execute(
            "SELECT COUNT(*) FROM sich_codes WHERE benutzer_id=? AND benutzt=''",
            (benutzer_id,),
        ).fetchone()[0])
    finally:
        con.close()


# ---------------------------------------------------------------- Geräte

def geraet_anlegen(name, art="standort", standort="", unternehmen_id=None,
                   benutzer_id=None, browser="", vertrauen_tage=0):
    kennung = secrets.token_urlsafe(18)
    vertrauen_bis = ""
    if vertrauen_tage:
        vertrauen_bis = (datetime.now() + timedelta(days=vertrauen_tage)).isoformat(timespec="seconds")
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO sich_geraete (id, name, art, standort, unternehmen_id,"
                " benutzer_id, erstellt, letzte_nutzung, vertrauen_bis, browser)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (kennung, str(name or "")[:80], art, standort or "", unternehmen_id,
                 benutzer_id, _jetzt(), _jetzt(), vertrauen_bis, str(browser or "")[:200]),
            )
    finally:
        con.close()
    return kennung


def geraet(kennung):
    if not kennung:
        return None
    con = db()
    try:
        zeile = con.execute("SELECT * FROM sich_geraete WHERE id=?", (kennung,)).fetchone()
        return dict(zeile) if zeile else None
    finally:
        con.close()


def geraet_vertraut(kennung, benutzer_id):
    g = geraet(kennung)
    if not g or g["gesperrt"] or g["art"] != "vertrauenswuerdig":
        return False
    if g["benutzer_id"] != benutzer_id:
        return False
    return bool(g["vertrauen_bis"]) and g["vertrauen_bis"] > _jetzt()


def geraet_gesehen(kennung, browser=""):
    if not kennung:
        return
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "UPDATE sich_geraete SET letzte_nutzung=?, browser=COALESCE(NULLIF(?,''), browser) WHERE id=?",
                (_jetzt(), str(browser or "")[:200], kennung),
            )
    finally:
        con.close()


def geraet_sperren(kennung, gesperrt=True):
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "UPDATE sich_geraete SET gesperrt=? WHERE id=?", (1 if gesperrt else 0, kennung)
            )
            if gesperrt:
                con.execute(
                    "UPDATE sich_sitzungen SET widerrufen=? WHERE geraet_id=? AND widerrufen=''",
                    (_jetzt(), kennung),
                )
    finally:
        con.close()


def geraet_loeschen(kennung):
    geraet_sperren(kennung, True)
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute("DELETE FROM sich_geraete WHERE id=?", (kennung,))
    finally:
        con.close()


def geraete(art=None, unternehmen_id=None):
    con = db()
    try:
        bedingungen, werte = [], []
        if art:
            bedingungen.append("art=?")
            werte.append(art)
        if unternehmen_id is not None:
            bedingungen.append("(unternehmen_id=? OR unternehmen_id IS NULL)")
            werte.append(unternehmen_id)
        wo = (" WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
        return [dict(z) for z in con.execute(
            f"SELECT * FROM sich_geraete{wo} ORDER BY letzte_nutzung DESC LIMIT 300", werte
        )]
    finally:
        con.close()


# ---------------------------------------------------------------- Benutzer

def benutzer_anlegen(email, name, passwort, rolle, unternehmen_id,
                     muss_wechseln=False):
    email = str(email or "").strip().lower()
    if "@" not in email:
        raise ValueError("Bitte eine E-Mail-Adresse angeben.")
    if rolle not in ROLLEN_SCHLUESSEL:
        raise ValueError("Unbekannte Rolle.")
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln)"
                " VALUES (?,?,?,?,?)",
                (email, str(name or "")[:120], hashen(passwort), _jetzt(),
                 1 if muss_wechseln else 0),
            )
            neue_id = con.execute("SELECT last_insert_rowid()").fetchone()[0]
            con.execute(
                "INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle)"
                " VALUES (?,?,?)",
                (neue_id, unternehmen_id, rolle),
            )
        return int(neue_id)
    finally:
        con.close()


def benutzer(kennung=None, email=None):
    con = db()
    try:
        if email:
            zeile = con.execute(
                "SELECT * FROM sich_benutzer WHERE email=?", (str(email).strip().lower(),)
            ).fetchone()
        else:
            zeile = con.execute("SELECT * FROM sich_benutzer WHERE id=?", (kennung,)).fetchone()
        if not zeile:
            return None
        person = dict(zeile)
        person["rollen"] = [dict(z) for z in con.execute(
            "SELECT * FROM sich_benutzer_rollen WHERE benutzer_id=?", (person["id"],)
        )]
        return person
    finally:
        con.close()


def benutzer_liste():
    con = db()
    try:
        leute = [dict(z) for z in con.execute(
            "SELECT * FROM sich_benutzer ORDER BY name, email"
        )]
        for person in leute:
            person["rollen"] = [dict(z) for z in con.execute(
                "SELECT * FROM sich_benutzer_rollen WHERE benutzer_id=?", (person["id"],)
            )]
        return leute
    finally:
        con.close()


def benutzer_anzahl():
    con = db()
    try:
        return int(con.execute("SELECT COUNT(*) FROM sich_benutzer WHERE aktiv=1").fetchone()[0])
    finally:
        con.close()


def passwort_setzen(benutzer_id, passwort, muss_wechseln=False):
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "UPDATE sich_benutzer SET passwort=?, muss_passwort_wechseln=? WHERE id=?",
                (hashen(passwort), 1 if muss_wechseln else 0, benutzer_id),
            )
    finally:
        con.close()


def anmelden(email, passwort, browser=""):
    """Prüft E-Mail und Passwort.

    Gibt (person, grund) zurück. ``person`` ist None, wenn es nicht passt.
    Bei Erfolg wird ein alter Hash still auf das neue Verfahren umgestellt.
    """
    email = str(email or "").strip().lower()
    warten = gebremst("benutzer:" + email)
    if warten:
        return None, f"Zu viele Fehlversuche. Bitte {warten} Sekunden warten."
    person = benutzer(email=email)
    if not person or not person["aktiv"]:
        versuch_merken("benutzer:" + email, "benutzer", False)
        return None, "E-Mail oder Passwort stimmt nicht."
    richtig, veraltet = pruefen(passwort, person["passwort"])
    if not richtig:
        versuch_merken("benutzer:" + email, "benutzer", False)
        return None, "E-Mail oder Passwort stimmt nicht."
    versuch_merken("benutzer:" + email, "benutzer", True)
    if veraltet:
        passwort_setzen(person["id"], passwort, bool(person["muss_passwort_wechseln"]))
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "UPDATE sich_benutzer SET letzte_anmeldung=? WHERE id=?", (_jetzt(), person["id"])
            )
    finally:
        con.close()
    return person, ""


def rolle_von(person, unternehmen_id):
    for eintrag in person.get("rollen", []):
        if eintrag["unternehmen_id"] == unternehmen_id:
            return eintrag
    return None


def rechte_von(person, unternehmen_id):
    """Die Rechte dieses Benutzers in diesem Unternehmen."""
    eintrag = rolle_von(person, unternehmen_id)
    if not eintrag:
        return set()
    rechte = set(ROLLEN_RECHTE.get(eintrag["rolle"], set()))
    for zusatz in json.loads(eintrag.get("zusatz") or "[]"):
        if zusatz in RECHTE_SCHLUESSEL:
            rechte.add(zusatz)
    for entzug in json.loads(eintrag.get("entzug") or "[]"):
        rechte.discard(entzug)
    return rechte


def rolle_setzen(benutzer_id, unternehmen_id, rolle, zusatz=None, entzug=None):
    if rolle not in ROLLEN_SCHLUESSEL:
        raise ValueError("Unbekannte Rolle.")
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle, zusatz, entzug)"
                " VALUES (?,?,?,?,?) ON CONFLICT(benutzer_id, unternehmen_id)"
                " DO UPDATE SET rolle=excluded.rolle, zusatz=excluded.zusatz, entzug=excluded.entzug",
                (benutzer_id, unternehmen_id, rolle,
                 json.dumps(sorted(set(zusatz or []))), json.dumps(sorted(set(entzug or [])))),
            )
    finally:
        con.close()


def benutzer_abschalten(benutzer_id, aktiv=False):
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "UPDATE sich_benutzer SET aktiv=? WHERE id=?", (1 if aktiv else 0, benutzer_id)
            )
    finally:
        con.close()
    if not aktiv:
        sitzungen_widerrufen(benutzer_id=benutzer_id)


# ---------------------------------------------------------------- Protokoll

def protokollieren(wer, bereich, objekt, was, vorher="", nachher="",
                   unternehmen_id=None, quelle=""):
    """Hält eine Änderung fest: wer, was, wann, vorher und nachher.

    Wird von den anderen Arbeitspaketen mitgenutzt (Festlegung FB10).
    """
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute(
                "INSERT INTO sich_protokoll (zeit, wer, unternehmen_id, bereich, objekt,"
                " was, vorher, nachher, quelle) VALUES (?,?,?,?,?,?,?,?,?)",
                (_jetzt(), str(wer or "")[:120], unternehmen_id, str(bereich or "")[:60],
                 str(objekt or "")[:120], str(was or "")[:200],
                 str(vorher or "")[:1000], str(nachher or "")[:1000], str(quelle or "")[:60]),
            )
    finally:
        con.close()


def protokoll(bereich="", unternehmen_id=None, grenze=200):
    con = db()
    try:
        bedingungen, werte = [], []
        if bereich:
            bedingungen.append("bereich=?")
            werte.append(bereich)
        if unternehmen_id is not None:
            bedingungen.append("(unternehmen_id=? OR unternehmen_id IS NULL)")
            werte.append(unternehmen_id)
        wo = (" WHERE " + " AND ".join(bedingungen)) if bedingungen else ""
        werte.append(int(grenze))
        return [dict(z) for z in con.execute(
            f"SELECT * FROM sich_protokoll{wo} ORDER BY id DESC LIMIT ?", werte
        )]
    finally:
        con.close()
