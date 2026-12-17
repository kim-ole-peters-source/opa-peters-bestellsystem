#!/usr/bin/env python3
"""Regressionstest: ausschließlich synthetische Daten in temporärem Verzeichnis."""
from email.message import EmailMessage
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auftragsmail_stichtag as altmail
import auftraege as aut
import kundenbestellungen as kb
import mailbasis as mb


def mail(mid, datum, betreff="Alte Nachricht"):
    m = EmailMessage()
    m["Message-ID"] = "<" + mid + "@test.invalid>"
    m["Date"] = datum
    m["From"] = "test@test.invalid"
    m["To"] = "shop@test.invalid"
    m["Subject"] = betreff
    m.set_content("Test")
    return m.as_bytes()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "test.sqlite"
        backup = Path(tmp) / "backup.sqlite"
        tenant = [1]
        kb.init(str(db))
        aut.init(str(db), kb, {"unternehmen": lambda: tenant[0]})
        mb.init(str(db), str(Path(tmp) / "ablage"), {"unternehmen": lambda: tenant[0]})
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE unternehmen(id INTEGER PRIMARY KEY, name TEXT)")
            con.execute("INSERT INTO unternehmen VALUES(1, 'OPA PETERS Eis')")
            con.execute("""INSERT INTO kb_bestellungen(id, fremd_id, bestellnummer, bestellt_am, eingegangen_am, unternehmen_id)
                VALUES(1,'old-order','M-12345678','2026-11-15','2026-11-15',1)""")
            for mid, datum, bereich, richtung, bestellung_id, uid in [
                ("alt", "2021-06-05", "auftrag", "ein", None, 1),
                ("nov", "2026-11-30 23:59:59", "auftrag", "ein", None, 1),
                ("dez", "2026-12-01 00:00:00", "auftrag", "ein", None, 1),
                ("linked", "2026-11-30", "auftrag", "ein", 1, 1),
                ("sent", "2026-11-30", "auftrag", "aus", None, 1),
                ("invoice", "2026-11-30", "buchhaltung", "ein", None, 1),
                ("unknown", None, "auftrag", "ein", None, 1),
                ("other", "2026-11-30", "auftrag", "ein", None, 2),
            ]:
                con.execute("""INSERT INTO mail_nachrichten(unternehmen_id,konto,message_id,richtung,bereich,betreff,datum,bestellung_id,importiert_am)
                    VALUES(?, 'test', ?, ?, ?, ?, ?, ?, '2026-12-17')""",
                    (uid, mid, richtung, bereich, mid, datum, bestellung_id))
            con.execute("INSERT INTO mail_anhaenge(nachricht_id,dokument_id,dateiname) SELECT id, 42, 'test.pdf' FROM mail_nachrichten WHERE message_id IN ('alt','linked')")
            assert altmail.anzahl(con) == 2
        assert {x["titel"] for x in aut.aufgaben_offen() if x["art"] == "mail_unklar"} == {"dez", "unknown"}
        assert {x["betreff"] for x in mb.ungeklaerte_mails()} == {"dez", "sent", "unknown"}
        raw_old = mail("reimport", "Mon, 30 Nov 2026 23:59:00 +0100")
        raw_new = mail("new", "Tue, 01 Dec 2026 00:00:00 +0100")
        assert mb.nachricht_einlesen(raw_old, "test") == (None, False, None)
        assert mb.nachricht_einlesen(raw_new, "test")[1]
        assert not mb.nachricht_einlesen(raw_new, "test")[1]
        assert mb.nachricht_einlesen(mail("oldlinked", "Mon, 30 Nov 2026 20:00:00 +0100", "M-12345678"), "test")[2] == 1
        assert mb.nachricht_einlesen(mail("oldinvoice", "Mon, 30 Nov 2026 20:00:00 +0100"), "test", "buchhaltung")[1]
        tenant[0] = 2
        assert mb.nachricht_einlesen(mail("oldother", "Mon, 30 Nov 2026 20:00:00 +0100"), "test")[1]
        tenant[0] = 1
        cli = [sys.executable, str(Path(__file__).with_name("altmails_bereinigen.py")), "--datenbank", str(db)]
        subprocess.run(cli, check=True)
        with sqlite3.connect(db) as con:
            assert altmail.anzahl(con) == 2
        subprocess.run(cli + ["--anwenden", "--sicherung", str(backup)], check=True)
        with sqlite3.connect(db) as con:
            assert altmail.anzahl(con) == 0
            assert con.execute("SELECT COUNT(*) FROM kb_bestellungen").fetchone()[0] == 1
            assert con.execute("SELECT COUNT(*) FROM mail_anhaenge").fetchone()[0] == 1
            assert con.execute("SELECT COUNT(*) FROM mail_nachrichten").fetchone()[0] == 10
        with sqlite3.connect(backup) as con:
            assert altmail.anzahl(con) == 2
        assert mb.nachricht_einlesen(raw_old, "test") == (None, False, None)
        print("PASS: Stichtag, Dashboard, Wiederimport, Mandant, Buchhaltung, Aufträge, Anhänge, Vorschau, Sicherung und bereinigte DB")


if __name__ == "__main__":
    main()
