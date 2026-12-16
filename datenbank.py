#!/usr/bin/env python3
"""Zentrale Datenbankgrundlagen für die OPA PETERS Zentrale.

Hier liegt alles, was beide Datenbanken gemeinsam brauchen:

* Verbindungen mit einheitlichen Einstellungen (WAL, Wartezeit bei Sperren)
* eine Versionsnummer je Datenbank, damit ablesbar ist, welcher
  Strukturschritt schon gelaufen ist
* Transaktionen, die bei einem Fehler vollständig zurückgenommen werden
* Hilfsmittel für additive Strukturänderungen (Spalte ergänzen, Tabelle anlegen)
* Zählstände für den Vergleich vor und nach einer Sicherung oder Migration

Erst eingeführt in AP02. Vorher hatte jede Datei ihre eigene Verbindung ohne
WAL, ohne Wartezeit und ohne Transaktionen.
"""

import os
import sqlite3
import suchhilfe as _suchhilfe
import threading
from contextlib import contextmanager

# Wie lange eine Abfrage auf eine gesperrte Datenbank wartet, bevor sie
# aufgibt. SQLite sperrt beim Schreiben; ohne Wartezeit bricht eine
# gleichzeitige Abfrage sofort ab.
SPERR_WARTEZEIT_MS = 15000
VERBINDUNGS_TIMEOUT = 30

# Je Datenbankdatei einmalig: WAL einschalten. WAL bleibt in der Datei
# gespeichert, der Schritt muss also nur einmal laufen – wir merken uns die
# Datei trotzdem, um bei jedem Start nicht unnötig zu schalten.
_eingerichtet = set()
_einrichten_lock = threading.Lock()

# Verschachtelungstiefe je Verbindung. An einer sqlite3-Verbindung selbst
# lassen sich keine eigenen Merkmale ablegen, deshalb eine eigene Zuordnung.
_tiefe = {}
_tiefe_lock = threading.Lock()


# AP13: Standortrechte für eingeschränkte Konten. ``LESE_FILTER`` (gesetzt von zugriffsstandorte) schreibt Lese-Abfragen
# (SELECT/WITH) so um, dass nur Datensätze erlaubter Standorte sichtbar sind. Schreibende Befehle bleiben unberührt.
LESE_FILTER = None


SCHREIB_FILTER = None      # AP13: schreibt UPDATE/DELETE eingeschränkter Konten um (gleiche Standortbedingung wie beim Lesen)
SCHREIB_PRUEFUNG = None    # AP13: nach einem INSERT: (Tabelle, Bedingung) oder None


def _nach_insert(verbindung, sql, cursor):
    """Ein eingeschränktes Konto darf keinen Datensatz für einen fremden Standort anlegen: sonst zurückrollen und abbrechen."""
    prueft = SCHREIB_PRUEFUNG
    if not prueft:
        return
    ziel = prueft(sql)
    if not ziel:
        return
    tabelle, bedingung = ziel
    zeile = sqlite3.Connection.execute(verbindung, f"SELECT 1 FROM {tabelle} WHERE rowid=? AND ({bedingung})", (cursor.lastrowid,)).fetchone()
    if zeile is None:
        verbindung.rollback()
        raise PermissionError("Dieser Standort ist für das Konto nicht freigegeben.")


class _FilterCursor(sqlite3.Cursor):
    def execute(self, sql, *args):
        f, w = LESE_FILTER, SCHREIB_FILTER
        neu = f(sql) if f else sql
        neu = w(neu) if w else neu
        erg = super().execute(neu, *args)
        _nach_insert(self.connection, sql, self)
        return erg


class FilterVerbindung(sqlite3.Connection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Suche: op_passt(text, anfrage) = 1, wenn alle Suchbegriffe passen (Teilwort, Umlaute, Reihenfolge, Tippfehler) – gleiche Regeln wie überall
        self.create_function("op_passt", 2, lambda t, q: 1 if _suchhilfe.passt(t or "", q or "") else 0, deterministic=True)

    def execute(self, sql, *args):
        f, w = LESE_FILTER, SCHREIB_FILTER
        neu = f(sql) if f else sql
        neu = w(neu) if w else neu
        cur = super().execute(neu, *args)
        _nach_insert(self, sql, cur)
        return cur

    def cursor(self, factory=_FilterCursor):
        return super().cursor(factory)


def verbinden(pfad, timeout=VERBINDUNGS_TIMEOUT):
    """Eine Verbindung mit den einheitlichen Einstellungen.

    Jede Anfrage bekommt ihre eigene Verbindung. Das ist Absicht: so kann der
    Webserver mehrere Anfragen gleichzeitig bearbeiten, ohne dass sich zwei
    Anfragen eine Verbindung teilen (SQLite-Verbindungen sind dafür nicht
    gedacht).
    """
    con = sqlite3.connect(pfad, timeout=timeout, factory=FilterVerbindung)
    con.row_factory = sqlite3.Row
    con.execute(f"PRAGMA busy_timeout={SPERR_WARTEZEIT_MS}")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def einrichten(pfad):
    """Einmalig je Datenbankdatei: WAL einschalten.

    WAL (Write-Ahead Logging) erlaubt Lesen und Schreiben gleichzeitig. Ohne
    WAL sperrt ein Schreibvorgang die ganze Datei, und alle anderen warten.

    Gibt den gesetzten Modus zurück, oder None wenn die Datei fehlt.
    """
    if pfad in _eingerichtet:
        return None
    with _einrichten_lock:
        if pfad in _eingerichtet:
            return None
        verzeichnis = os.path.dirname(os.path.abspath(pfad))
        if verzeichnis:
            os.makedirs(verzeichnis, exist_ok=True)
        con = verbinden(pfad)
        try:
            modus = con.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            con.execute("PRAGMA synchronous=NORMAL")
            con.commit()
        finally:
            con.close()
        _eingerichtet.add(pfad)
        return modus


@contextmanager
def transaktion(con):
    """Alles oder nichts.

    Bricht etwas in der Mitte ab, wird der ganze Vorgang zurückgenommen –
    statt die Hälfte gespeichert zu lassen. Verschachtelte Aufrufe sind
    erlaubt: nur der äußerste schreibt fest.

    ``BEGIN IMMEDIATE`` holt die Schreibsperre sofort, nicht erst beim ersten
    Schreibvorgang. Dadurch wartet eine zweite Anfrage am Anfang statt
    mittendrin abzubrechen.
    """
    schluessel = id(con)
    with _tiefe_lock:
        tiefe = _tiefe.get(schluessel, 0)
        _tiefe[schluessel] = tiefe + 1
    if tiefe:
        # verschachtelt: der äußerste Aufruf schreibt fest
        try:
            yield con
        finally:
            with _tiefe_lock:
                _tiefe[schluessel] -= 1
        return
    eigene = not con.in_transaction
    try:
        if eigene:
            con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    except Exception:
        try:
            con.rollback()
        except Exception:
            pass
        raise
    finally:
        with _tiefe_lock:
            _tiefe.pop(schluessel, None)


# ---------------------------------------------------------------- Struktur

def version(con):
    """Der Strukturstand dieser Datenbank. 0 = noch nie gesetzt."""
    return int(con.execute("PRAGMA user_version").fetchone()[0])


def setze_version(con, nummer):
    con.execute(f"PRAGMA user_version={int(nummer)}")


def tabellen(con):
    return [
        row[0]
        for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
    ]


def spalten(con, tabelle):
    return [row[1] for row in con.execute(f"PRAGMA table_info({tabelle})").fetchall()]


def hat_tabelle(con, tabelle):
    return bool(
        con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (tabelle,)
        ).fetchone()
    )


def spalte_ergaenzen(con, tabelle, spalte, definition):
    """Fügt eine Spalte hinzu, wenn sie fehlt. Mehrfach aufrufbar.

    Gibt True zurück, wenn tatsächlich etwas ergänzt wurde.
    """
    if not hat_tabelle(con, tabelle):
        return False
    if spalte in spalten(con, tabelle):
        return False
    con.execute(f"ALTER TABLE {tabelle} ADD COLUMN {spalte} {definition}")
    return True


def schritt(con, nummer, beschreibung, arbeit):
    """Führt einen Strukturschritt genau einmal aus, in einer Transaktion.

    `nummer` ist der Stand, den die Datenbank nach dem Schritt hat. Ist sie
    schon so weit, passiert nichts. Bricht der Schritt ab, bleibt der alte
    Stand – es gibt keinen halben Schritt.

    Gibt True zurück, wenn der Schritt gelaufen ist.
    """
    if version(con) >= nummer:
        return False
    with transaktion(con):
        arbeit(con)
        setze_version(con, nummer)
    return True


# ---------------------------------------------------------------- Zählstände

def zaehlstand(con, nur=None):
    """Wie viele Zeilen in jeder Tabelle stehen.

    Grundlage für den Vergleich vor und nach einer Sicherung, einer
    Wiederherstellung oder einer Migration: gleiche Zahlen, keine verlorenen
    Daten.
    """
    ergebnis = {}
    for name in tabellen(con):
        if nur and name not in nur:
            continue
        try:
            ergebnis[name] = int(con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])
        except sqlite3.Error:
            ergebnis[name] = -1
    return ergebnis


def zaehlstand_vergleich(vorher, nachher):
    """Vergleicht zwei Zählstände.

    Gibt eine Liste von Abweichungen zurück: (Tabelle, vorher, nachher).
    Leere Liste = alles gleich.
    """
    abweichungen = []
    for name in sorted(set(vorher) | set(nachher)):
        a = vorher.get(name)
        b = nachher.get(name)
        if a != b:
            abweichungen.append((name, a, b))
    return abweichungen


# ---------------------------------------------------------------- Sicheres Kopieren

def kopieren(quell_pfad, ziel_pfad):
    """Kopiert eine Datenbank konsistent, auch während sie benutzt wird.

    Ein einfaches `cp` auf eine laufende SQLite-Datei kann einen Zwischenstand
    erwischen, der sich später nicht öffnen lässt. `VACUUM INTO` schreibt
    dagegen einen in sich geschlossenen Stand heraus.

    Gibt die Größe der erzeugten Datei in Bytes zurück.
    """
    if os.path.exists(ziel_pfad):
        os.remove(ziel_pfad)
    con = verbinden(quell_pfad)
    try:
        con.execute("VACUUM INTO ?", (ziel_pfad,))
    finally:
        con.close()
    return os.path.getsize(ziel_pfad)


def pruefen(pfad):
    """Prüft eine Datenbankdatei auf Lesbarkeit und innere Stimmigkeit.

    Gibt (True, "ok") oder (False, Grund) zurück.
    """
    if not os.path.exists(pfad):
        return False, "Datei fehlt"
    try:
        con = verbinden(pfad)
    except sqlite3.Error as fehler:
        return False, f"nicht zu öffnen: {fehler}"
    try:
        ergebnis = con.execute("PRAGMA integrity_check").fetchone()[0]
        if str(ergebnis).lower() != "ok":
            return False, f"Prüfung meldet: {ergebnis}"
        con.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
        return True, "ok"
    except sqlite3.Error as fehler:
        return False, f"Prüfung fehlgeschlagen: {fehler}"
    finally:
        con.close()


# ---------------------------------------------------------------- Dateien

_datei_lock = threading.Lock()


def datei_sicher_schreiben(pfad, text):
    """Schreibt eine Textdatei so, dass sie nie halb beschrieben zurückbleibt.

    Erst in eine Nebendatei, dann umbenennen. Das Umbenennen ist auf einem
    Dateisystem ein einzelner Schritt: entweder der alte oder der neue Stand,
    nie eine Mischung. Dazu eine Sperre, damit zwei gleichzeitige Anfragen
    sich nicht überschreiben.
    """
    with _datei_lock:
        verzeichnis = os.path.dirname(os.path.abspath(pfad)) or "."
        os.makedirs(verzeichnis, exist_ok=True)
        neben = pfad + ".neu"
        # 0600: nur der Dienstbenutzer darf die Datei lesen – von Anfang an,
        # nicht erst nach einem späteren Nachziehen der Rechte.
        fd = os.open(neben, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(neben, pfad)
        try:
            os.chmod(pfad, 0o600)
        except OSError:
            pass
