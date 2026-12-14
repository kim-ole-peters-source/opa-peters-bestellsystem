#!/usr/bin/env python3
"""AP11 – Zentrale Mitarbeiterverwaltung: Stammdaten, Vergütungsverlauf (verschlüsselt), kontrollierte Übernahme,
Abwesenheiten und Urlaub.

Es gibt KEINE zweite Mitarbeiterverwaltung: die Personenliste (Name, aktiv, dauerhafte Kennung) bleibt ``time_employees`` in den
Einstellungen (siehe ``mitarbeiter.py``). Dieses Modul ergänzt je Kennung die Stammdaten (``pers_stamm``), den Vergütungsverlauf
(``pers_verguetung``) und die Abwesenheiten. Jede Person gehört genau einem Unternehmen.

Vergütungsdaten stehen NICHT mehr in ``settings.json``: sie liegen verschlüsselt in der Datenbank. Der Schlüssel liegt in einer
eigenen Datei (``personal.key``, nur für den Dienst lesbar) und gehört – wie ``zugang.key`` – nicht in die Sicherung.
"""
import json
import os
import re
import threading
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from datenbank import verbinden, transaktion, spalte_ergaenzen

TZ = ZoneInfo("Europe/Berlin")
H = {}
DB_PFAD = ""
DATEN = ""
_schluessel_lock = threading.Lock()

BESCHAEFTIGUNGSARTEN = [("vollzeit", "Vollzeit"), ("teilzeit", "Teilzeit"), ("aushilfe", "Aushilfe"), ("minijob", "Minijob"), ("unbestimmt", "noch nicht festgelegt")]
VERGUETUNGSMODELLE = [("stunde", "Stundenlohn"), ("monat", "Monatliches Festgehalt"), ("offen", "noch nicht festgelegt")]
ABWESENHEITSARTEN = [("urlaub", "Urlaub"), ("krank", "Krankheit"), ("ueberstunden", "Überstundenabbau"), ("unbezahlt", "Unbezahlte Abwesenheit")]
ABWESENHEIT_STATUS = [("beantragt", "beantragt"), ("genehmigt", "genehmigt"), ("abgelehnt", "abgelehnt"), ("storniert", "storniert")]
WOCHENTAGE = [(1, "Mo"), (2, "Di"), (3, "Mi"), (4, "Do"), (5, "Fr"), (6, "Sa"), (7, "So")]
UEBERNAHME_DATUM = "1970-01-01"          # „gilt seit unbekannt“: so wirkte der einzige Stundenlohn der Einstellungen bisher auch rückwirkend


class Fehler(Exception):
    pass


def init(db_pfad, daten_ordner, helfer):
    global DB_PFAD, DATEN
    DB_PFAD, DATEN = db_pfad, daten_ordner
    H.update(helfer)
    struktur()


def U():
    return int(H["unternehmen"]())


def con_():
    return verbinden(DB_PFAD)


def jetzt_text():
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def heute():
    return datetime.now(TZ).date()


def euro(cent):
    if cent is None:
        return "–"
    vorzeichen = "-" if cent < 0 else ""
    cent = abs(int(cent))
    return f"{vorzeichen}{cent // 100:,}".replace(",", ".") + f",{cent % 100:02d} €"


def stunden_text(minuten, vorzeichen=False):
    m = int(minuten or 0)
    v = "-" if m < 0 else ("+" if vorzeichen and m > 0 else "")
    m = abs(m)
    return f"{v}{m // 60}:{m % 60:02d} Std."


def tag(wert):
    """Text oder date -> date (ISO)."""
    if isinstance(wert, datetime):
        return wert.date()
    if isinstance(wert, date):
        return wert
    try:
        return date.fromisoformat(str(wert)[:10])
    except ValueError:
        raise Fehler("Bitte ein gültiges Datum angeben (JJJJ-MM-TT).")


# ---------------------------------------------------------------- Struktur

def struktur():
    """Additive, mehrfach ausführbare Strukturänderungen (CLAUDE.md §4)."""
    con = con_()
    try:
        with transaktion(con):
            con.executescript("""
            CREATE TABLE IF NOT EXISTS pers_stamm (
                mitarbeiter_id TEXT PRIMARY KEY, unternehmen_id INTEGER NOT NULL DEFAULT 1,
                vorname TEXT NOT NULL DEFAULT '', nachname TEXT NOT NULL DEFAULT '', nummer TEXT NOT NULL DEFAULT '',
                beschaeftigungsart TEXT NOT NULL DEFAULT 'unbestimmt', verguetungsmodell TEXT NOT NULL DEFAULT 'offen',
                eintritt TEXT NOT NULL DEFAULT '', austritt TEXT NOT NULL DEFAULT '',
                wochenstunden_min INTEGER NOT NULL DEFAULT 0, arbeitstage TEXT NOT NULL DEFAULT '', arbeitstage_grund TEXT NOT NULL DEFAULT '',
                azk_aktiv INTEGER NOT NULL DEFAULT 0, azk_start TEXT NOT NULL DEFAULT '', azk_anfangssaldo_min INTEGER NOT NULL DEFAULT 0,
                geprueft INTEGER NOT NULL DEFAULT 0, erstellt_am TEXT NOT NULL DEFAULT '', geaendert_am TEXT NOT NULL DEFAULT '', geaendert_von TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS pers_stamm_u ON pers_stamm(unternehmen_id);
            CREATE TABLE IF NOT EXISTS pers_standorte (mitarbeiter_id TEXT NOT NULL, standort_id TEXT NOT NULL, PRIMARY KEY (mitarbeiter_id, standort_id));
            CREATE TABLE IF NOT EXISTS pers_verguetung (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, mitarbeiter_id TEXT NOT NULL,
                gueltig_ab TEXT NOT NULL, modell TEXT NOT NULL, betrag_enc TEXT NOT NULL, grund TEXT NOT NULL DEFAULT '',
                erstellt_von TEXT NOT NULL DEFAULT '', erstellt_am TEXT NOT NULL DEFAULT '', quelle TEXT NOT NULL DEFAULT 'hand'
            );
            CREATE INDEX IF NOT EXISTS pers_verguetung_m ON pers_verguetung(mitarbeiter_id, gueltig_ab);
            CREATE TRIGGER IF NOT EXISTS pers_verguetung_kein_update BEFORE UPDATE ON pers_verguetung BEGIN SELECT RAISE(ABORT, 'Vergütungsverlauf ist nicht änderbar'); END;
            CREATE TRIGGER IF NOT EXISTS pers_verguetung_kein_delete BEFORE DELETE ON pers_verguetung BEGIN SELECT RAISE(ABORT, 'Vergütungsverlauf ist nicht löschbar'); END;
            CREATE TABLE IF NOT EXISTS pers_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, zeit TEXT NOT NULL, benutzer TEXT NOT NULL DEFAULT '',
                mitarbeiter_id TEXT NOT NULL DEFAULT '', aktion TEXT NOT NULL, vorher TEXT NOT NULL DEFAULT '', nachher TEXT NOT NULL DEFAULT '', grund TEXT NOT NULL DEFAULT ''
            );
            CREATE TRIGGER IF NOT EXISTS pers_log_kein_update BEFORE UPDATE ON pers_log BEGIN SELECT RAISE(ABORT, 'Protokoll ist nicht änderbar'); END;
            CREATE TRIGGER IF NOT EXISTS pers_log_kein_delete BEFORE DELETE ON pers_log BEGIN SELECT RAISE(ABORT, 'Protokoll ist nicht löschbar'); END;
            CREATE TABLE IF NOT EXISTS pers_abwesenheit (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, mitarbeiter_id TEXT NOT NULL,
                art TEXT NOT NULL, von TEXT NOT NULL, bis TEXT NOT NULL, stunden_pro_tag_min INTEGER, tage_manuell REAL, tage_grund TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'beantragt', notiz TEXT NOT NULL DEFAULT '', erstellt_von TEXT NOT NULL DEFAULT '', erstellt_am TEXT NOT NULL DEFAULT '',
                entschieden_von TEXT NOT NULL DEFAULT '', entschieden_am TEXT NOT NULL DEFAULT '', entscheidung_grund TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1
            );
            CREATE INDEX IF NOT EXISTS pers_abw_m ON pers_abwesenheit(mitarbeiter_id, von);
            CREATE TABLE IF NOT EXISTS pers_urlaub_jahr (
                mitarbeiter_id TEXT NOT NULL, jahr INTEGER NOT NULL, anspruch REAL NOT NULL DEFAULT 0, uebertrag REAL NOT NULL DEFAULT 0,
                bestaetigt INTEGER NOT NULL DEFAULT 0, notiz TEXT NOT NULL DEFAULT '', geaendert_von TEXT NOT NULL DEFAULT '', geaendert_am TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (mitarbeiter_id, jahr)
            );
            CREATE TABLE IF NOT EXISTS pers_urlaub_anpassung (
                id INTEGER PRIMARY KEY AUTOINCREMENT, mitarbeiter_id TEXT NOT NULL, jahr INTEGER NOT NULL, tage REAL NOT NULL, grund TEXT NOT NULL,
                benutzer TEXT NOT NULL DEFAULT '', zeit TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS pers_urlaub_anp_kein_update BEFORE UPDATE ON pers_urlaub_anpassung BEGIN SELECT RAISE(ABORT, 'Anpassungen sind nicht änderbar'); END;
            CREATE TRIGGER IF NOT EXISTS pers_urlaub_anp_kein_delete BEFORE DELETE ON pers_urlaub_anpassung BEGIN SELECT RAISE(ABORT, 'Anpassungen sind nicht löschbar'); END;
            CREATE TABLE IF NOT EXISTS pers_konto_buchung (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, mitarbeiter_id TEXT NOT NULL, monat TEXT NOT NULL,
                art TEXT NOT NULL, minuten INTEGER NOT NULL, grund TEXT NOT NULL, benutzer TEXT NOT NULL DEFAULT '', zeit TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS pers_konto_b_kein_update BEFORE UPDATE ON pers_konto_buchung BEGIN SELECT RAISE(ABORT, 'Kontobuchungen sind nicht änderbar'); END;
            CREATE TRIGGER IF NOT EXISTS pers_konto_b_kein_delete BEFORE DELETE ON pers_konto_buchung BEGIN SELECT RAISE(ABORT, 'Kontobuchungen sind nicht löschbar'); END;
            CREATE TABLE IF NOT EXISTS pers_konto_monat (
                mitarbeiter_id TEXT NOT NULL, monat TEXT NOT NULL, soll_min INTEGER NOT NULL, ist_min INTEGER NOT NULL, angerechnet_min INTEGER NOT NULL,
                saldo_min INTEGER NOT NULL, uebertrag_min INTEGER NOT NULL, kumuliert_min INTEGER NOT NULL, festgeschrieben_von TEXT NOT NULL DEFAULT '',
                festgeschrieben_am TEXT NOT NULL DEFAULT '', PRIMARY KEY (mitarbeiter_id, monat)
            );
            CREATE TABLE IF NOT EXISTS pers_export_staende (
                id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, monat TEXT NOT NULL, erstellt_am TEXT NOT NULL, erstellt_von TEXT NOT NULL DEFAULT '',
                dateiname TEXT NOT NULL, sha256 TEXT NOT NULL, groesse INTEGER NOT NULL, vollstaendig INTEGER NOT NULL DEFAULT 0, hinweise TEXT NOT NULL DEFAULT '', inhalt_hash TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS pers_meta (unternehmen_id INTEGER NOT NULL, schluessel TEXT NOT NULL, wert TEXT, PRIMARY KEY (unternehmen_id, schluessel));
            """)
    finally:
        con.close()


# ---------------------------------------------------------------- Schlüssel und Verschlüsselung

def _schluessel_pfad():
    return os.environ.get("PERSONAL_SCHLUESSEL_DATEI") or os.path.join(DATEN, "personal.key")


def _fernet():
    from cryptography.fernet import Fernet
    pfad = _schluessel_pfad()
    with _schluessel_lock:
        if not os.path.isfile(pfad):
            con = con_()
            try:
                vorhanden = con.execute("SELECT 1 FROM pers_verguetung LIMIT 1").fetchone()
            finally:
                con.close()
            if vorhanden:
                raise Fehler("Der Schlüssel für die Vergütungsdaten (personal.key) fehlt. Es wird kein neuer erzeugt, damit nichts unlesbar wird. Bitte den gesicherten Schlüssel zurücklegen (siehe docs/WIEDERHERSTELLUNG.md).")
            schluessel = Fernet.generate_key()
            fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(schluessel)
        with open(pfad, "rb") as f:
            schluessel = f.read().strip()
    return Fernet(schluessel)


def verguetung_vorhanden():
    """Gibt es verschlüsselte Vergütungsdaten? (dann ist der Schlüssel zwingend nötig)"""
    con = con_()
    try:
        return bool(con.execute("SELECT 1 FROM pers_verguetung LIMIT 1").fetchone())
    except Exception:
        return False
    finally:
        con.close()


def schluessel_pfad():
    return _schluessel_pfad()


def verschluesseln(text):
    return _fernet().encrypt(str(text).encode("utf-8")).decode("ascii")


def entschluesseln(token):
    from cryptography.fernet import InvalidToken
    try:
        return _fernet().decrypt(str(token).encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        raise Fehler("Dieser Wert ist nicht lesbar (Schlüssel passt nicht).")


# ---------------------------------------------------------------- Protokoll

def _log(con, benutzer, mid, aktion, vorher="", nachher="", grund=""):
    """Eigenes, unveränderbares Personalprotokoll. Beträge stehen hier NIE drin."""
    con.execute("INSERT INTO pers_log (unternehmen_id, zeit, benutzer, mitarbeiter_id, aktion, vorher, nachher, grund) VALUES (?,?,?,?,?,?,?,?)",
                (U(), jetzt_text(), str(benutzer or ""), mid or "", aktion, str(vorher)[:500], str(nachher)[:500], str(grund)[:500]))


def log_lesen(mid="", limit=200):
    con = con_()
    try:
        if mid:
            return con.execute("SELECT * FROM pers_log WHERE unternehmen_id=? AND mitarbeiter_id=? ORDER BY id DESC LIMIT ?", (U(), mid, limit)).fetchall()
        return con.execute("SELECT * FROM pers_log WHERE unternehmen_id=? ORDER BY id DESC LIMIT ?", (U(), limit)).fetchall()
    finally:
        con.close()


# ---------------------------------------------------------------- Stammdaten

def _teile_name(name):
    teile = str(name or "").strip().split()
    return (teile[0], " ".join(teile[1:])) if teile else ("", "")


def person_laden(mid, con=None):
    """Person aus der Liste der Einstellungen (Name, aktiv) + Stammdaten. None, wenn sie nicht zu diesem Unternehmen gehört."""
    p = H["mitarbeiter"].nach_id(mid)
    if not p:
        return None
    eigene = con is None
    con = con or con_()
    try:
        s = con.execute("SELECT * FROM pers_stamm WHERE mitarbeiter_id=?", (mid,)).fetchone()
        standorte = [r["standort_id"] for r in con.execute("SELECT standort_id FROM pers_standorte WHERE mitarbeiter_id=? ORDER BY standort_id", (mid,))]
    finally:
        if eigene:
            con.close()
    d = {"id": mid, "name": p["name"], "aktiv": bool(p.get("active", True)), "stamm": dict(s) if s else None, "standorte": standorte,
         "monatsstunden_alt": p.get("monthly_hours", 0)}
    return d


def personen_liste(nur_aktive=False):
    con = con_()
    try:
        stamm = {r["mitarbeiter_id"]: r for r in con.execute("SELECT * FROM pers_stamm WHERE unternehmen_id=?", (U(),))}
        standorte = {}
        for r in con.execute("SELECT * FROM pers_standorte"):
            standorte.setdefault(r["mitarbeiter_id"], []).append(r["standort_id"])
    finally:
        con.close()
    erg = []
    for p in H["mitarbeiter"].personen(nur_aktive=nur_aktive):
        erg.append({"id": p["id"], "name": p["name"], "aktiv": bool(p.get("active", True)), "stamm": dict(stamm[p["id"]]) if p["id"] in stamm else None,
                    "standorte": sorted(standorte.get(p["id"], [])), "monatsstunden_alt": p.get("monthly_hours", 0)})
    erg.sort(key=lambda x: x["name"].lower())
    return erg


def _naechste_nummer(con):
    n = 0
    for r in con.execute("SELECT nummer FROM pers_stamm WHERE unternehmen_id=?", (U(),)):
        m = re.search(r"(\d+)$", r["nummer"] or "")
        if m:
            n = max(n, int(m.group(1)))
    return f"M-{n + 1:03d}"


def _pruefe_stamm(w):
    if w.get("beschaeftigungsart") not in dict(BESCHAEFTIGUNGSARTEN):
        raise Fehler("Bitte eine Beschäftigungsart wählen.")
    if w.get("verguetungsmodell") not in dict(VERGUETUNGSMODELLE):
        raise Fehler("Bitte ein Vergütungsmodell wählen.")
    for feld in ("eintritt", "austritt"):
        if w.get(feld):
            tag(w[feld])
    if w.get("eintritt") and w.get("austritt") and tag(w["austritt"]) < tag(w["eintritt"]):
        raise Fehler("Das Austrittsdatum liegt vor dem Eintrittsdatum.")
    if int(w.get("wochenstunden_min") or 0) < 0 or int(w.get("wochenstunden_min") or 0) > 60 * 60:
        raise Fehler("Die Wochenarbeitszeit ist unplausibel.")
    tage = [t for t in str(w.get("arbeitstage") or "").split(",") if t]
    if any(t not in "1234567" or len(t) != 1 for t in tage) or len(set(tage)) != len(tage):
        raise Fehler("Die Arbeitstage sind ungültig.")


def stamm_speichern(mid, werte, benutzer, standorte=None, name_aendern=True):
    """Stammdaten anlegen/ändern. Name (Vor-/Nachname) wird in die Personenliste der Einstellungen zurückgeschrieben
    (gleiche Kennung – PIN, Zeiten, Bestellungen bleiben zugeordnet). Vergütung läuft ausschließlich über ``verguetung_setzen``."""
    p = H["mitarbeiter"].nach_id(mid)
    if not p:
        raise Fehler("Diese Person gibt es in diesem Unternehmen nicht.")
    vorname, nachname = str(werte.get("vorname", "")).strip(), str(werte.get("nachname", "")).strip()
    if not vorname:
        raise Fehler("Bitte einen Vornamen eintragen.")
    werte = dict(werte)
    werte["arbeitstage"] = ",".join(sorted(set(t for t in str(werte.get("arbeitstage") or "").split(",") if t)))
    _pruefe_stamm(werte)
    con = con_()
    try:
        with transaktion(con):
            alt = con.execute("SELECT * FROM pers_stamm WHERE mitarbeiter_id=?", (mid,)).fetchone()
            nummer = str(werte.get("nummer") or "").strip() or (alt["nummer"] if alt and alt["nummer"] else _naechste_nummer(con))
            doppelt = con.execute("SELECT 1 FROM pers_stamm WHERE unternehmen_id=? AND nummer=? AND mitarbeiter_id!=?", (U(), nummer, mid)).fetchone()
            if doppelt:
                raise Fehler(f"Die Mitarbeiternummer {nummer} ist schon vergeben.")
            azk = 1 if werte.get("azk_aktiv") else 0
            if azk and not int(werte.get("wochenstunden_min") or 0):
                raise Fehler("Ein Arbeitszeitkonto braucht eine vertragliche Wochenarbeitszeit.")
            azk_start = str(werte.get("azk_start") or (alt["azk_start"] if alt else "") or "")
            if azk and not azk_start:
                azk_start = heute().strftime("%Y-%m") + "-01"
            azk_anfang = alt["azk_anfangssaldo_min"] if alt else 0
            if alt and bool(alt["azk_aktiv"]) != bool(azk):
                _log(con, benutzer, mid, "arbeitszeitkonto_wechsel", vorher="aktiv" if alt["azk_aktiv"] else "aus", nachher="aktiv" if azk else "aus",
                     grund="Bestehende Salden bleiben unverändert; Berechnung ab Startmonat." if azk else "Bisherige Salden bleiben als festgeschrieben stehen.")
            felder = (vorname, nachname, nummer, werte["beschaeftigungsart"], werte["verguetungsmodell"], werte.get("eintritt") or "", werte.get("austritt") or "",
                      int(werte.get("wochenstunden_min") or 0), werte["arbeitstage"], str(werte.get("arbeitstage_grund") or "").strip(), azk, azk_start if azk else (alt["azk_start"] if alt else ""),
                      azk_anfang)
            if alt:
                con.execute("UPDATE pers_stamm SET vorname=?, nachname=?, nummer=?, beschaeftigungsart=?, verguetungsmodell=?, eintritt=?, austritt=?, wochenstunden_min=?, arbeitstage=?, "
                            "arbeitstage_grund=?, azk_aktiv=?, azk_start=?, azk_anfangssaldo_min=?, geprueft=1, geaendert_am=?, geaendert_von=? WHERE mitarbeiter_id=?", felder + (jetzt_text(), str(benutzer), mid))
            else:
                con.execute("INSERT INTO pers_stamm (vorname, nachname, nummer, beschaeftigungsart, verguetungsmodell, eintritt, austritt, wochenstunden_min, arbeitstage, arbeitstage_grund, azk_aktiv, azk_start, "
                            "azk_anfangssaldo_min, geprueft, erstellt_am, geaendert_am, geaendert_von, mitarbeiter_id, unternehmen_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?,?)",
                            felder + (jetzt_text(), jetzt_text(), str(benutzer), mid, U()))
            if alt:
                geaendert = [k for k, v in (("beschaeftigungsart", werte["beschaeftigungsart"]), ("eintritt", werte.get("eintritt") or ""), ("austritt", werte.get("austritt") or ""),
                                            ("wochenstunden", int(werte.get("wochenstunden_min") or 0)), ("arbeitstage", werte["arbeitstage"])) if str(alt[{"wochenstunden": "wochenstunden_min"}.get(k, k)]) != str(v)]
                _log(con, benutzer, mid, "stammdaten_geaendert", nachher=", ".join(geaendert) or "(Name/Weiteres)")
            else:
                _log(con, benutzer, mid, "stammdaten_angelegt")
            if standorte is not None:
                con.execute("DELETE FROM pers_standorte WHERE mitarbeiter_id=?", (mid,))
                for s in sorted(set(standorte)):
                    con.execute("INSERT INTO pers_standorte (mitarbeiter_id, standort_id) VALUES (?,?)", (mid, str(s)))
    finally:
        con.close()
    if name_aendern:
        neuer_name = (vorname + " " + nachname).strip()
        if neuer_name != p["name"]:
            _name_setzen(mid, neuer_name, benutzer)


def _name_setzen(mid, neuer_name, benutzer):
    """Namensänderung über den bestehenden Weg: gleiche Kennung, PIN und Zuordnungen bleiben, Zeiten ziehen den Namen nach."""
    einst = H["load_settings"]()
    vorher = [dict(e) for e in H["mitarbeiter"]._roh_liste(einst)]
    liste = [dict(e) for e in vorher]
    key = H["normalize_text_key"](neuer_name)
    for e in liste:
        if e.get("id") != mid and H["normalize_text_key"](e.get("name", "")) == key:
            raise Fehler("Eine andere Person heißt schon so.")
    for e in liste:
        if e.get("id") == mid:
            e["name"] = neuer_name
    einst["time_employees"] = liste
    H["save_settings"](einst)
    H["mitarbeiter"].umbenennungen_nachziehen(DB_PFAD, vorher, liste, wer=str(benutzer))


def aktiv_setzen(mid, aktiv, benutzer, austritt=None):
    """Aktiv/inaktiv. Inaktive dürfen nichts mehr buchen; alle historischen Daten bleiben."""
    einst = H["load_settings"]()
    liste = [dict(e) for e in H["mitarbeiter"]._roh_liste(einst)]
    gefunden = False
    for e in liste:
        if e.get("id") == mid and int(e.get("unternehmen_id") or 1) == U():
            e["active"] = bool(aktiv)
            gefunden = True
    if not gefunden:
        raise Fehler("Diese Person gibt es in diesem Unternehmen nicht.")
    einst["time_employees"] = liste
    H["save_settings"](einst)
    con = con_()
    try:
        with transaktion(con):
            if not aktiv and austritt:
                con.execute("UPDATE pers_stamm SET austritt=? WHERE mitarbeiter_id=? AND austritt=''", (tag(austritt).isoformat(), mid))
            _log(con, benutzer, mid, "aktiviert" if aktiv else "deaktiviert", nachher=str(austritt or ""))
    finally:
        con.close()


def neue_person(vorname, nachname, benutzer, **werte):
    """Neue Person in der bestehenden Personenliste anlegen (mit Kennung) und Stammdaten dazu."""
    name = (str(vorname).strip() + " " + str(nachname).strip()).strip()
    if not str(vorname).strip():
        raise Fehler("Bitte einen Vornamen eintragen.")
    einst = H["load_settings"]()
    liste = [dict(e) for e in H["mitarbeiter"]._roh_liste(einst)]
    key = H["normalize_text_key"](name)
    if any(H["normalize_text_key"](e.get("name", "")) == key for e in liste):
        raise Fehler("Eine Person mit diesem Namen gibt es schon.")
    mid = H["mitarbeiter"].neue_id()
    liste.append({"id": mid, "name": name, "active": True, "monthly_hours": 0, "unternehmen_id": U()})
    einst["time_employees"] = liste
    H["save_settings"](einst)
    w = {"vorname": vorname, "nachname": nachname, "beschaeftigungsart": "unbestimmt", "verguetungsmodell": "offen", "eintritt": "", "austritt": "", "wochenstunden_min": 0, "arbeitstage": ""}
    w.update(werte)
    stamm_speichern(mid, w, benutzer, name_aendern=False)
    return mid


# ---------------------------------------------------------------- Vergütung

def verguetung_setzen(mid, modell, betrag_cent, gueltig_ab, grund, benutzer, quelle="hand"):
    """Neuer Eintrag im Vergütungsverlauf (nie überschreiben). Beträge sind verschlüsselt; im Protokoll steht nie ein Betrag."""
    if modell not in ("stunde", "monat"):
        raise Fehler("Bitte Stundenlohn oder Festgehalt wählen.")
    betrag_cent = int(betrag_cent)
    if betrag_cent <= 0 or betrag_cent > 100_000_00:
        raise Fehler("Der Betrag ist unplausibel.")
    ab = tag(gueltig_ab)
    if not str(grund or "").strip() and quelle == "hand":
        raise Fehler("Bitte kurz begründen (z. B. „Lohnerhöhung“).")
    if not H["mitarbeiter"].nach_id(mid):
        raise Fehler("Diese Person gibt es in diesem Unternehmen nicht.")
    con = con_()
    try:
        with transaktion(con):
            con.execute("INSERT INTO pers_verguetung (unternehmen_id, mitarbeiter_id, gueltig_ab, modell, betrag_enc, grund, erstellt_von, erstellt_am, quelle) VALUES (?,?,?,?,?,?,?,?,?)",
                        (U(), mid, ab.isoformat(), modell, verschluesseln(betrag_cent), str(grund or "")[:300], str(benutzer), jetzt_text(), quelle))
            con.execute("UPDATE pers_stamm SET verguetungsmodell=? WHERE mitarbeiter_id=?", (modell, mid))
            _log(con, benutzer, mid, "verguetung_geaendert", nachher=f"{'Stundenlohn' if modell == 'stunde' else 'Festgehalt'} ab {ab.isoformat()}", grund=grund)
    finally:
        con.close()


def verguetung_verlauf(mid):
    """Vollständiger Verlauf (alt → neu), Beträge entschlüsselt. NUR für Aufrufer mit dem Recht ``loehne.sehen``."""
    con = con_()
    try:
        zeilen = con.execute("SELECT * FROM pers_verguetung WHERE mitarbeiter_id=? AND unternehmen_id=? ORDER BY gueltig_ab, id", (mid, U())).fetchall()
    finally:
        con.close()
    erg = []
    for z in zeilen:
        try:
            betrag = int(entschluesseln(z["betrag_enc"]))
        except Fehler:
            betrag = None
        erg.append({"id": z["id"], "gueltig_ab": z["gueltig_ab"], "modell": z["modell"], "betrag": betrag, "grund": z["grund"], "von": z["erstellt_von"], "am": z["erstellt_am"], "quelle": z["quelle"]})
    return erg


def verguetung_am(mid, datum, verlauf=None):
    """Gültiger Satz an einem Tag: {"modell","betrag","gueltig_ab"} oder None. Bei gleichem Datum gilt der zuletzt erfasste Eintrag."""
    verlauf = verlauf if verlauf is not None else verguetung_verlauf(mid)
    d = tag(datum).isoformat()
    gueltig = [v for v in verlauf if v["gueltig_ab"] <= d]
    if not gueltig:
        return None
    return sorted(gueltig, key=lambda v: (v["gueltig_ab"], v["id"]))[-1]


# ---------------------------------------------------------------- Kontrollierte Übernahme (mit Vorschau)

def uebernahme_vorschau():
    """Was würde die Übernahme tun? Ändert nichts. Wiederholbar."""
    einst = H["load_settings"]()
    con = con_()
    try:
        vorhanden = {r["mitarbeiter_id"] for r in con.execute("SELECT mitarbeiter_id FROM pers_stamm WHERE unternehmen_id=?", (U(),))}
        wage_vorhanden = {r["mitarbeiter_id"] for r in con.execute("SELECT DISTINCT mitarbeiter_id FROM pers_verguetung WHERE unternehmen_id=?", (U(),))}
        zeilen = []
        pins = einst.get("mitarbeiter_pins") or {}
        for p in H["mitarbeiter"].personen():
            mid = p["id"]
            n_zeit = con.execute("SELECT COUNT(*) FROM time_entries WHERE mitarbeiter_id=?", (mid,)).fetchone()[0]
            lohn = float(p.get("hourly_wage") or 0)
            zeilen.append({"id": mid, "name": p["name"], "aktiv": bool(p.get("active", True)), "stamm_da": mid in vorhanden, "pin": mid in pins,
                           "zeiten": n_zeit, "lohn_in_einstellungen": lohn > 0, "lohn_uebernommen": mid in wage_vorhanden,
                           "monatsstunden_alt": float(p.get("monthly_hours") or 0)})
    finally:
        con.close()
    neu = [z for z in zeilen if not z["stamm_da"]]
    lohn_offen = [z for z in zeilen if z["lohn_in_einstellungen"]]
    return {"personen": zeilen, "neu": len(neu), "lohn_zu_verschieben": len(lohn_offen), "gesamt": len(zeilen)}


def uebernehmen(benutzer):
    """Legt für jede Person Stammdaten an (Kennung, PIN, Zeiten, Bestellungen bleiben unverändert) und verschiebt vorhandene Stundenlöhne
    aus ``settings.json`` in den verschlüsselten Vergütungsverlauf. Erst nach erfolgreichem Zurücklesen werden sie aus den Einstellungen entfernt.
    Mehrfach ausführbar; löscht keine Person, keine PIN, keine Zeit. -> {"neu":…, "loehne":…}"""
    einst = H["load_settings"]()
    liste = [dict(e) for e in H["mitarbeiter"]._roh_liste(einst)]
    neu = loehne = 0
    con = con_()
    try:
        with transaktion(con):
            for e in liste:
                mid = e.get("id")
                if not mid or int(e.get("unternehmen_id") or 1) != U():
                    continue
                if not con.execute("SELECT 1 FROM pers_stamm WHERE mitarbeiter_id=?", (mid,)).fetchone():
                    vor, nach = _teile_name(e.get("name"))
                    con.execute("INSERT INTO pers_stamm (mitarbeiter_id, unternehmen_id, vorname, nachname, nummer, beschaeftigungsart, verguetungsmodell, geprueft, erstellt_am, geaendert_am, geaendert_von) "
                                "VALUES (?,?,?,?,?,?,?,0,?,?,?)", (mid, U(), vor, nach, _naechste_nummer(con), "unbestimmt", "offen", jetzt_text(), jetzt_text(), "Übernahme"))
                    _log(con, benutzer, mid, "uebernommen", nachher="Stammdaten aus den bisherigen Einstellungen angelegt – bitte prüfen")
                    neu += 1
                lohn = float(e.get("hourly_wage") or 0)
                if lohn > 0 and not con.execute("SELECT 1 FROM pers_verguetung WHERE mitarbeiter_id=?", (mid,)).fetchone():
                    cent = int(round(lohn * 100))
                    con.execute("INSERT INTO pers_verguetung (unternehmen_id, mitarbeiter_id, gueltig_ab, modell, betrag_enc, grund, erstellt_von, erstellt_am, quelle) VALUES (?,?,?,?,?,?,?,?,?)",
                                (U(), mid, UEBERNAHME_DATUM, "stunde", verschluesseln(cent), "Übernahme des bisherigen Stundenlohns aus den Einstellungen", str(benutzer), jetzt_text(), "uebernahme"))
                    con.execute("UPDATE pers_stamm SET verguetungsmodell='stunde' WHERE mitarbeiter_id=? AND verguetungsmodell='offen'", (mid,))
                    _log(con, benutzer, mid, "verguetung_uebernommen", nachher="Stundenlohn aus den Einstellungen verschoben (gilt seit unbekannt)")
                    loehne += 1
        # Zurücklesen prüfen, dann erst aus den Einstellungen entfernen
        eigene = [e for e in liste if e.get("id") and int(e.get("unternehmen_id") or 1) == U()]
        for e in eigene:
            mid = e.get("id")
            if float(e.get("hourly_wage") or 0) > 0:
                verlauf = verguetung_verlauf(mid)
                if not verlauf or verlauf[0]["betrag"] is None:
                    raise Fehler("Die Vergütung konnte nicht sicher übernommen werden – nichts wurde aus den Einstellungen entfernt.")
        for e in eigene:
            e["hourly_wage"] = 0
        einst["time_employees"] = liste
        H["save_settings"](einst)
    finally:
        con.close()
    return {"neu": neu, "loehne": loehne}


# ---------------------------------------------------------------- Abwesenheiten

def tages_soll_min(stamm):
    """Tägliche Sollarbeitszeit aus Wochenstunden und vereinbarten Arbeitstagen; None, wenn nicht ableitbar."""
    if not stamm:
        return None
    tage = [t for t in str(stamm.get("arbeitstage") or "").split(",") if t]
    if not tage or not int(stamm.get("wochenstunden_min") or 0):
        return None
    return int(round(int(stamm["wochenstunden_min"]) / len(tage)))


def arbeitstage_zaehlen(stamm, von, bis):
    """Anzahl vereinbarter Arbeitstage im Zeitraum – nur aus den hinterlegten Arbeitstagen, nie pauschal 5-Tage-Woche. None = nicht ableitbar.
    Gesetzliche Feiertage werden NICHT automatisch abgezogen (Annahme siehe docs/AP11_BERECHNUNGSANNAHMEN.md)."""
    tage = {int(t) for t in str((stamm or {}).get("arbeitstage") or "").split(",") if t}
    if not tage:
        return None
    n, d = 0, tag(von)
    ende = tag(bis)
    while d <= ende:
        if d.isoweekday() in tage:
            n += 1
        d += timedelta(days=1)
    return n


def _abw_tage(a, stamm):
    """Tage einer Abwesenheit: manuell bestätigt, sonst aus den Arbeitstagen. None = unklar."""
    if a["tage_manuell"] is not None:
        return float(a["tage_manuell"])
    return arbeitstage_zaehlen(stamm, a["von"], a["bis"])


def abwesenheit_anlegen(mid, art, von, bis, benutzer, notiz="", stunden_pro_tag_min=None, tage_manuell=None, tage_grund="", status="beantragt"):
    if art not in dict(ABWESENHEITSARTEN):
        raise Fehler("Unbekannte Art der Abwesenheit.")
    p = person_laden(mid)
    if not p:
        raise Fehler("Diese Person gibt es in diesem Unternehmen nicht.")
    v, b = tag(von), tag(bis)
    if b < v:
        raise Fehler("Das Ende liegt vor dem Beginn.")
    if (b - v).days > 366:
        raise Fehler("Der Zeitraum ist zu lang.")
    if art == "krank" and len(str(notiz)) > 0 and re.search(r"diagnos|krankheit:|befund", str(notiz), re.I):
        raise Fehler("Bitte keine medizinischen Angaben eintragen – es genügt „krank“.")
    stamm = p["stamm"] or {}
    if tage_manuell not in (None, ""):
        tage_manuell = float(str(tage_manuell).replace(",", "."))
        if not str(tage_grund).strip():
            raise Fehler("Bitte begründen, warum die Tage von Hand festgelegt werden.")
    else:
        tage_manuell = None
    if art == "ueberstunden" and not stamm.get("azk_aktiv"):
        raise Fehler("Überstundenabbau geht nur mit aktivem Arbeitszeitkonto.")
    con = con_()
    try:
        with transaktion(con):
            ueberschnitt = con.execute("SELECT id FROM pers_abwesenheit WHERE mitarbeiter_id=? AND status IN ('beantragt','genehmigt') AND von<=? AND bis>=?", (mid, b.isoformat(), v.isoformat())).fetchone()
            if ueberschnitt:
                raise Fehler("In diesem Zeitraum gibt es für die Person schon eine Abwesenheit.")
            cur = con.execute("INSERT INTO pers_abwesenheit (unternehmen_id, mitarbeiter_id, art, von, bis, stunden_pro_tag_min, tage_manuell, tage_grund, status, notiz, erstellt_von, erstellt_am) "
                              "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (U(), mid, art, v.isoformat(), b.isoformat(), stunden_pro_tag_min, tage_manuell, str(tage_grund)[:300], "beantragt", str(notiz)[:300], str(benutzer), jetzt_text()))
            aid = cur.lastrowid
            _log(con, benutzer, mid, "abwesenheit_angelegt", nachher=f"{dict(ABWESENHEITSARTEN)[art]} {v.isoformat()} bis {b.isoformat()}")
    finally:
        con.close()
    if status == "genehmigt":
        abwesenheit_entscheiden(aid, "genehmigt", benutzer)
    return aid


def abwesenheit_entscheiden(aid, entscheidung, benutzer, grund=""):
    """Genehmigen/ablehnen/stornieren. Genehmigung prüft: Tage ableitbar (Arbeitstage hinterlegt oder manuell bestätigt) und bei Urlaub genug Resturlaub."""
    if entscheidung not in ("genehmigt", "abgelehnt", "storniert"):
        raise Fehler("Unbekannte Entscheidung.")
    con = con_()
    try:
        with transaktion(con):
            a = con.execute("SELECT * FROM pers_abwesenheit WHERE id=? AND unternehmen_id=?", (aid, U())).fetchone()
            if not a:
                raise Fehler("Diese Abwesenheit gibt es nicht.")
            if a["status"] in ("abgelehnt", "storniert") or (a["status"] == "genehmigt" and entscheidung == "genehmigt"):
                raise Fehler("Diese Abwesenheit ist schon entschieden.")
            st = con.execute("SELECT * FROM pers_stamm WHERE mitarbeiter_id=?", (a["mitarbeiter_id"],)).fetchone()
            stamm = dict(st) if st else {}
            if entscheidung == "genehmigt":
                tage = _abw_tage(a, stamm)
                if a["art"] in ("urlaub", "krank", "ueberstunden") and tage is None:
                    raise Fehler("Die Arbeitstage der Person sind nicht hinterlegt. Bitte Arbeitstage eintragen oder die Tage von Hand mit Begründung festlegen.")
                if a["art"] == "urlaub":
                    jahr = int(a["von"][:4])
                    if a["bis"][:4] != a["von"][:4]:
                        raise Fehler("Urlaub über den Jahreswechsel bitte in zwei Abschnitten eintragen.")
                    k = _urlaub_konto(con, a["mitarbeiter_id"], jahr, stamm, ausser=aid)
                    if not k["bestaetigt"]:
                        raise Fehler("Der Urlaubsanspruch dieses Jahres ist noch nicht bestätigt. Bitte zuerst unter Urlaub eintragen und bestätigen.")
                    if tage > k["rest_nach_genehmigt"] + 1e-9:
                        raise Fehler(f"Es sind nur noch {k['rest_nach_genehmigt']:g} Urlaubstage frei – beantragt sind {tage:g}.")
                if a["art"] == "ueberstunden" and not stamm.get("azk_aktiv"):
                    raise Fehler("Überstundenabbau geht nur mit aktivem Arbeitszeitkonto.")
            if entscheidung in ("abgelehnt", "storniert") and not str(grund).strip() and a["status"] == "genehmigt":
                raise Fehler("Bitte begründen, warum eine genehmigte Abwesenheit zurückgenommen wird.")
            con.execute("UPDATE pers_abwesenheit SET status=?, entschieden_von=?, entschieden_am=?, entscheidung_grund=?, version=version+1 WHERE id=?",
                        (entscheidung, str(benutzer), jetzt_text(), str(grund)[:300], aid))
            _log(con, benutzer, a["mitarbeiter_id"], "abwesenheit_" + entscheidung, vorher=a["status"], nachher=f"{a['art']} {a['von']} bis {a['bis']}", grund=grund)
    finally:
        con.close()


def abwesenheiten(mid="", von=None, bis=None, status=None):
    con = con_()
    try:
        sql, par = "SELECT * FROM pers_abwesenheit WHERE unternehmen_id=?", [U()]
        if mid:
            sql += " AND mitarbeiter_id=?"
            par.append(mid)
        if von:
            sql += " AND bis>=?"
            par.append(tag(von).isoformat())
        if bis:
            sql += " AND von<=?"
            par.append(tag(bis).isoformat())
        if status:
            sql += " AND status IN (%s)" % ",".join("?" for _ in status)
            par += list(status)
        return con.execute(sql + " ORDER BY von, id", par).fetchall()
    finally:
        con.close()


# ---------------------------------------------------------------- Urlaub

def _urlaub_konto(con, mid, jahr, stamm, ausser=None):
    """Anspruch, Übertrag, Anpassungen, genommen (bis heute), genehmigt zukünftig, Rest. Nichts verfällt automatisch."""
    r = con.execute("SELECT * FROM pers_urlaub_jahr WHERE mitarbeiter_id=? AND jahr=?", (mid, jahr)).fetchone()
    anspruch = float(r["anspruch"]) if r else 0.0
    uebertrag = float(r["uebertrag"]) if r else 0.0
    bestaetigt = bool(r["bestaetigt"]) if r else False
    anpassung = sum(float(x["tage"]) for x in con.execute("SELECT tage FROM pers_urlaub_anpassung WHERE mitarbeiter_id=? AND jahr=?", (mid, jahr)))
    genommen = zukuenftig = 0.0
    unklar = 0
    h = heute().isoformat()
    sql = "SELECT * FROM pers_abwesenheit WHERE mitarbeiter_id=? AND art='urlaub' AND status='genehmigt' AND substr(von,1,4)=?"
    par = [mid, str(jahr)]
    if ausser:
        sql += " AND id!=?"
        par.append(ausser)
    for a in con.execute(sql, par):
        t = _abw_tage(a, stamm)
        if t is None:
            unklar += 1
            continue
        if a["bis"] < h:
            genommen += t
        elif a["von"] > h:
            zukuenftig += t
        else:                                     # läuft gerade: bis heute genommen, Rest zukünftig
            gesamt = t
            bisher = arbeitstage_zaehlen(stamm, a["von"], h) if a["tage_manuell"] is None else None
            if bisher is None:
                genommen += gesamt
            else:
                genommen += min(bisher, gesamt)
                zukuenftig += max(gesamt - bisher, 0)
    gesamt = anspruch + uebertrag + anpassung
    return {"anspruch": anspruch, "uebertrag": uebertrag, "anpassung": anpassung, "gesamt": gesamt, "genommen": genommen, "zukuenftig": zukuenftig,
            "rest": gesamt - genommen - zukuenftig, "rest_nach_genehmigt": gesamt - genommen - zukuenftig, "bestaetigt": bestaetigt, "unklar": unklar,
            "notiz": r["notiz"] if r else ""}


def urlaub_konto(mid, jahr):
    con = con_()
    try:
        s = con.execute("SELECT * FROM pers_stamm WHERE mitarbeiter_id=?", (mid,)).fetchone()
        return _urlaub_konto(con, mid, int(jahr), dict(s) if s else {})
    finally:
        con.close()


def urlaub_anteilig_vorschlag(mid, jahr, jahresanspruch):
    """NUR ein Vorschlag (nie automatisch gebucht): anteiliger Anspruch bei Eintritt/Austritt im Jahr, nach vollen Monaten."""
    con = con_()
    try:
        s = con.execute("SELECT eintritt, austritt FROM pers_stamm WHERE mitarbeiter_id=?", (mid,)).fetchone()
    finally:
        con.close()
    if not s:
        return None
    ab = max(tag(s["eintritt"]), date(jahr, 1, 1)) if s["eintritt"] else date(jahr, 1, 1)
    bis = min(tag(s["austritt"]), date(jahr, 12, 31)) if s["austritt"] else date(jahr, 12, 31)
    if ab.year != jahr or bis < ab:
        return None
    monate = 0
    for m in range(1, 13):
        erster, letzter = date(jahr, m, 1), (date(jahr, m, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        if ab <= erster and bis >= letzter:
            monate += 1
    return {"monate": monate, "tage": round(jahresanspruch * monate / 12 * 2) / 2}


def urlaub_festlegen(mid, jahr, anspruch, uebertrag, benutzer, notiz="", bestaetigt=True):
    """Jahresanspruch und Übertrag werden vom Verwalter festgelegt (nicht automatisch berechnet) und bestätigt."""
    if not H["mitarbeiter"].nach_id(mid):
        raise Fehler("Diese Person gibt es in diesem Unternehmen nicht.")
    anspruch, uebertrag = float(str(anspruch).replace(",", ".") or 0), float(str(uebertrag).replace(",", ".") or 0)
    if anspruch < 0 or anspruch > 60 or uebertrag < 0 or uebertrag > 60:
        raise Fehler("Die Urlaubstage sind unplausibel.")
    con = con_()
    try:
        with transaktion(con):
            alt = con.execute("SELECT * FROM pers_urlaub_jahr WHERE mitarbeiter_id=? AND jahr=?", (mid, int(jahr))).fetchone()
            con.execute("INSERT INTO pers_urlaub_jahr (mitarbeiter_id, jahr, anspruch, uebertrag, bestaetigt, notiz, geaendert_von, geaendert_am) VALUES (?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(mitarbeiter_id, jahr) DO UPDATE SET anspruch=excluded.anspruch, uebertrag=excluded.uebertrag, bestaetigt=excluded.bestaetigt, notiz=excluded.notiz, geaendert_von=excluded.geaendert_von, geaendert_am=excluded.geaendert_am",
                        (mid, int(jahr), anspruch, uebertrag, 1 if bestaetigt else 0, str(notiz)[:300], str(benutzer), jetzt_text()))
            _log(con, benutzer, mid, "urlaubsanspruch", vorher=f"{alt['anspruch']:g}+{alt['uebertrag']:g}" if alt else "", nachher=f"{anspruch:g}+{uebertrag:g} ({jahr})", grund=notiz)
    finally:
        con.close()


def urlaub_anpassen(mid, jahr, tage, grund, benutzer):
    tage = float(str(tage).replace(",", "."))
    if not tage or abs(tage) > 60:
        raise Fehler("Bitte eine Anzahl Tage ungleich 0 eintragen.")
    if not str(grund or "").strip():
        raise Fehler("Bitte die Anpassung begründen.")
    con = con_()
    try:
        with transaktion(con):
            con.execute("INSERT INTO pers_urlaub_anpassung (mitarbeiter_id, jahr, tage, grund, benutzer, zeit) VALUES (?,?,?,?,?,?)", (mid, int(jahr), tage, str(grund)[:300], str(benutzer), jetzt_text()))
            _log(con, benutzer, mid, "urlaub_angepasst", nachher=f"{tage:+g} Tage {jahr}", grund=grund)
    finally:
        con.close()


def urlaub_anpassungen(mid, jahr):
    con = con_()
    try:
        return con.execute("SELECT * FROM pers_urlaub_anpassung WHERE mitarbeiter_id=? AND jahr=? ORDER BY id", (mid, int(jahr))).fetchall()
    finally:
        con.close()


# ---------------------------------------------------------------- Kalender (Abwesenheiten als Terminart)

def kalender_quelle(von, bis, unternehmen_id, f=None):
    """Haken für ``produktion.ereignisse``: genehmigte Abwesenheiten. Ohne Recht sieht man nur „nicht verfügbar“ – nie die Art, nie Krankheit."""
    details = bool((f or {}).get("abwesenheit_details"))
    con = con_()
    ev = []
    try:
        namen = {p["id"]: p["name"] for p in H["mitarbeiter"].personen()} if int(unternehmen_id) == U() else {}
        for a in con.execute("SELECT * FROM pers_abwesenheit WHERE unternehmen_id=? AND status='genehmigt' AND von<=? AND bis>=?", (int(unternehmen_id), tag(bis).isoformat(), tag(von).isoformat())):
            name = namen.get(a["mitarbeiter_id"], "Mitarbeiter")
            standorte = []
            for r in con.execute("SELECT standort_id FROM pers_standorte WHERE mitarbeiter_id=?", (a["mitarbeiter_id"],)):
                standorte += [r["standort_id"], (H.get("standort_name") or (lambda s: s))(r["standort_id"])]
            art_name = dict(ABWESENHEITSARTEN)[a["art"]] if details else "nicht verfügbar"
            d, ende = tag(a["von"]), tag(a["bis"])
            while d <= ende:
                if tag(von) <= d <= tag(bis):
                    ev.append({"datum": d.isoformat(), "zeit": "", "typ": "abwesenheit", "art": "abwesenheit", "arten": ["abwesenheit"],
                               "titel": f"{art_name}: {name}" if details else f"Nicht verfügbar: {name}", "untertitel": "", "standort": "", "standorte": standorte,
                               "status": "genehmigt", "status_name": "genehmigt", "link": "/admin/personal/abwesenheiten" if details else "", "ueberfaellig": False, "kennzeichen": []})
                d += timedelta(days=1)
    finally:
        con.close()
    return ev
