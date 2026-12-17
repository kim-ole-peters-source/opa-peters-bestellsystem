#!/usr/bin/env python3
"""Vorschau bzw. gezielte Bereinigung nach Freigabe und mit SQLite-Sicherung.

Den Dienst für die Anwendung anhalten und den Datenbankpfad aus der
produktiven Konfiguration verwenden. Kein Zugriff auf WordPress oder IMAP.
"""
import argparse
import os
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auftragsmail_stichtag as altmail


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
    con = sqlite3.connect(uri + ("?mode=rw" if args.anwenden else "?mode=ro"), uri=True, timeout=30)
    try:
        # Mandant ausdrücklich prüfen, statt eine fremde Datenbank zu bereinigen.
        firma = con.execute("SELECT name FROM unternehmen WHERE id=?", (altmail.UNTERNEHMEN,)).fetchone()
        if not firma or firma[0].strip().lower() != "opa peters eis":
            raise RuntimeError("OPA PETERS Eis (Unternehmen 1) nicht eindeutig bestätigt.")
        if args.anwenden:
            con.execute("BEGIN IMMEDIATE")
        n = altmail.anzahl(con)
        print(f"Alte, nicht zugeordnete Eingangs-Auftragsmails vor {altmail.STICHTAG}: {n}")
        if not args.anwenden or not n:
            return
        ziel = args.sicherung.resolve()
        if ziel == db:
            raise RuntimeError("Sicherungsziel darf nicht die Produktivdatenbank sein.")
        fd = os.open(ziel, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        # Separate Leseverbindung: reservierte Schreibsperre schützt während der
        # Sicherung vor parallelen Änderungen. SQLite-Backup umfasst auch WAL.
        quelle = sqlite3.connect(uri + "?mode=ro", uri=True, timeout=30)
        kopie = sqlite3.connect(ziel)
        try:
            quelle.backup(kopie)
            if kopie.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Sicherungsprüfung fehlgeschlagen.")
            if altmail.anzahl(kopie) != n:
                raise RuntimeError("Sicherung und Vorschau stimmen nicht überein.")
        finally:
            kopie.close()
            quelle.close()
        entfernt = altmail.entfernen(con)
        if entfernt != n or altmail.anzahl(con):
            raise RuntimeError("Bereinigung nicht vollständig; Änderungen zurückgerollt.")
        con.commit()
        print(f"{entfernt} Vorgänge entfernt. Sicherung vorhanden. Keine Kundenaufträge gelöscht.")
    finally:
        if con.in_transaction:
            con.rollback()
        con.close()


if __name__ == "__main__":
    main()
