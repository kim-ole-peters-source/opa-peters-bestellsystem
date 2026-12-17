#!/usr/bin/env python3
"""Vorschau bzw. gezielte Bereinigung nach Freigabe und mit SQLite-Sicherung.

Online-Sicherung vor der kurzen Schreibtransaktion, exakter Vergleich
der zu entfernenden Datensätze mit der Sicherung. Kein Zugriff auf WordPress oder IMAP.
"""
import argparse
import os
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auftragsmail_stichtag as altmail


def betroffene(con):
    """Exakte Datensätze und Anhangsverweise, keine fremden Daten."""
    nachrichten = con.execute(
        "SELECT * FROM mail_nachrichten WHERE " + altmail.ALT_SQL + " ORDER BY id", altmail.ALT_PARAMS
    ).fetchall()
    anhaenge = con.execute(
        "SELECT * FROM mail_anhaenge WHERE nachricht_id IN "
        "(SELECT id FROM mail_nachrichten WHERE " + altmail.ALT_SQL + ") ORDER BY id", altmail.ALT_PARAMS
    ).fetchall()
    return nachrichten, anhaenge


def firma_pruefen(con):
    firma = con.execute("SELECT name FROM unternehmen WHERE id=?", (altmail.UNTERNEHMEN,)).fetchone()
    if not firma or firma[0].strip().lower() != "opa peters eis":
        raise RuntimeError("OPA PETERS Eis (Unternehmen 1) nicht eindeutig bestätigt.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datenbank", required=True, type=Path)
    p.add_argument("--anwenden", action="store_true")
    p.add_argument("--sicherung", type=Path)
    args = p.parse_args()
    if args.anwenden and not args.sicherung:
        p.error("--anwenden erfordert --sicherung (neue Sicherungsdatei)")
    db = args.datenbank.resolve(strict=True)
    uri = db.as_uri()
    con = sqlite3.connect(uri + ("?mode=rw" if args.anwenden else "?mode=ro"), uri=True, timeout=5)
    try:
        firma_pruefen(con)
        n = altmail.anzahl(con)
        print(f"Alte, nicht zugeordnete Eingangs-Auftragsmails vor {altmail.STICHTAG}: {n}", flush=True)
        if not args.anwenden or not n:
            return
        ziel = args.sicherung.resolve()
        if ziel == db:
            raise RuntimeError("Sicherungsziel darf nicht die Produktivdatenbank sein.")
        fd = os.open(ziel, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        # Online-Sicherung ohne reservierte Schreibsperre. Andere Bestellungen
        # können während der Kopie weiter eingehen.
        quelle = sqlite3.connect(uri + "?mode=ro", uri=True, timeout=5)
        kopie = sqlite3.connect(ziel)
        try:
            quelle.backup(kopie, pages=128, sleep=0.05)
            if kopie.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Sicherungsprüfung fehlgeschlagen.")
            firma_pruefen(kopie)
            gesichert = betroffene(kopie)
        finally:
            kopie.close()
            quelle.close()
        # Erst jetzt kurz sperren. Falls inzwischen eine Zuordnung oder ein
        # anderer Eingriff erfolgt ist, nichts löschen und sicher abbrechen.
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        firma_pruefen(con)
        aktuell = betroffene(con)
        if aktuell != gesichert:
            raise RuntimeError("Betroffene Nachrichten seit Sicherung verändert. Nichts gelöscht.")
        n = len(aktuell[0])
        vorher = con.total_changes
        entfernt = altmail.entfernen(con)
        if entfernt != n or altmail.anzahl(con) or con.total_changes-vorher != n+len(aktuell[1]):
            raise RuntimeError("Unerwartete Datenänderung; Änderungen zurückgerollt.")
        con.commit()
        print(f"{entfernt} Vorgänge entfernt. Sicherung vorhanden. Keine Kundenaufträge gelöscht.", flush=True)
        print(f"Sicherung: {ziel}", flush=True)
    finally:
        if con.in_transaction:
            con.rollback()
        con.close()


if __name__ == "__main__":
    main()
