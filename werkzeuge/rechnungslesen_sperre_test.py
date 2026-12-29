#!/usr/bin/env python3
"""Rechnungserkennung nach dem Mailabruf sperrt die Datenbank nicht: Eine Datei, die lange zum Lesen braucht, darf Bestellungen nicht aufhalten.
Ohne Netz, eigene Datenbank.  python werkzeuge/rechnungslesen_sperre_test.py"""
import email.message, os, shutil, signal, stat, sys, threading, time
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HIER, os.path.join(HIER, "werkzeuge")]
import lasttest as lt
import datenbank as dbk
import kalkulation as kalk
import mailbasis as mab
import rechnungen as rg
import rechnungsdateien as rd

D, U, ERG = "/tmp/op-rechnungslesen", 1, []


def pruefe(nr, text, ok, mehr=""):
    ERG.append(bool(ok))
    print(f"{nr} {'OK    ' if ok else 'FEHLER'} {text}" + (f"  [{mehr}]" if mehr != "" else ""))


def main():
    shutil.rmtree(D, ignore_errors=True); os.makedirs(D + "/bin")
    p = lt.starten(HIER, D, {"COCKPIT_API_TOKEN": "t"}); p.send_signal(signal.SIGTERM); p.wait(timeout=30)
    db = D + "/bestellsystem.db"
    mab.ABLAGE, mab.DB_PFAD, mab.H["unternehmen"] = D + "/ablage", db, (lambda: U)
    kalk.init(db); rg.init(db, {})
    con = dbk.verbinden(db)
    # langsames Leseprogramm: 18 Sekunden je Datei, länger als die Wartezeit der Datenbank (15 Sekunden)
    langsam = D + "/bin/pdftotext"
    open(langsam, "w").write(f"#!/bin/sh\nsleep 18\nexec {shutil.which('pdftotext')} \"$@\"\n"); os.chmod(langsam, os.stat(langsam).st_mode | stat.S_IEXEC)
    os.environ["PATH"] = D + "/bin:" + os.environ["PATH"]
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"], m["Date"] = "a@b.example", "c@d.example", "Rechnung", "<s1@b.example>", "Wed, 16 Dec 2026 10:00:00 +0100"
    m.set_content("Anbei.")
    pdf = rd.rechnung_pdf("Eisrohstoffe Nord GmbH", "RE-1", "16.12.2026", [("1", "ZU-250", "Zucker 25 kg Sack", "1", "Sa", "31,50", "", "31,50")], netto="31,50")
    m.add_attachment(pdf, maintype="application", subtype="pdf", filename="RE-1.pdf")
    m.add_attachment(b"%PDF-1.4 kaputt", maintype="application", subtype="pdf", filename="kaputt.pdf")
    post = mab.SimuliertesPostfach(); post.eingang.append(m.as_bytes())
    mab.abrufen(post, "c@d.example", "buchhaltung")
    con.execute("CREATE TABLE IF NOT EXISTS probe (t REAL)"); con.commit()

    ergebnis, wartezeiten, fehler, fertig = {}, [], [], threading.Event()

    def erkennen():
        c = dbk.verbinden(db)
        try:
            ergebnis["stats"] = rg.aus_mails(c, U, "Test", grenze=25, einzeln=True)
        except Exception as f:
            ergebnis["stats"] = repr(f)
        finally:
            c.close(); fertig.set()
    t0 = time.time(); threading.Thread(target=erkennen).start()
    while not fertig.is_set():
        a = time.time()
        try:
            with dbk.transaktion(con):
                con.execute("INSERT INTO probe VALUES (?)", (a,))
        except Exception as f:
            fehler.append(type(f).__name__ + ": " + str(f))
        wartezeiten.append(time.time() - a); time.sleep(0.2)
    dauer = time.time() - t0
    pruefe("S1", "Lesen dauerte länger als die Wartezeit der Datenbank", dauer > 15, round(dauer, 1))
    pruefe("S2", "Bestellungen konnten währenddessen durchgehend gespeichert werden", not fehler, fehler[:2] or len(wartezeiten))
    pruefe("S3", "kein Schreibvorgang wartete länger als eine Sekunde", max(wartezeiten) < 1, round(max(wartezeiten), 2))
    pruefe("S4", "Rechnung erkannt, unlesbare Datei vermerkt, kein Fehler", ergebnis["stats"] == (1, 0, 1, 0), ergebnis["stats"])
    os.environ["PATH"] = os.environ["PATH"].split(":", 1)[1]
    pruefe("S5", "zweiter Lauf liest nichts erneut", rg.aus_mails(con, U, "Test", grenze=25, einzeln=True) == (0, 2, 0, 0))
    pfad = con.execute("SELECT pfad FROM doc_ablage WHERE dateiname='RE-1.pdf'").fetchone()[0]
    a = time.time(); neben = rg.vorlesen_nebenher(pfad, "RE-1.pdf"); a = time.time() - a
    pruefe("S6", "eigener Prozess liest dasselbe wie der direkte Weg", neben == rg.vorlesen(pdf, "RE-1.pdf"), f"{a:.2f} s")
    os.environ["PATH"], rg.LESEN_HOECHSTENS = D + "/bin:" + os.environ["PATH"], 2
    try:
        rg.vorlesen_nebenher(pfad, "RE-1.pdf"); ok = False
    except rg.RgFehler:
        ok = True
    pruefe("S7", "nach der Höchstzeit wird abgebrochen und verständlich gemeldet", ok)
    gelesen, echt = [], rg.vorlesen_nebenher
    for i in range(3):
        m = email.message.EmailMessage()
        m["From"], m["To"], m["Subject"], m["Message-ID"], m["Date"] = "a@b.example", "c@d.example", "Rechnung", f"<r{i}@b.example>", "Wed, 16 Dec 2026 10:00:00 +0100"
        m.set_content("Anbei."); m.add_attachment(b"%PDF-1.4 " + str(i).encode(), maintype="application", subtype="pdf", filename=f"R{i}.pdf"); post.eingang.append(m.as_bytes())
    mab.abrufen(post, "c@d.example", "buchhaltung")

    def gestoert(pfad, name):
        gelesen.append(name)
        if name == "R2.pdf":
            raise RuntimeError("Probe")
        raise rg.RgFehler("keine Rechnung")
    rg.vorlesen_nebenher = gestoert
    for _ in range(5):
        rg.aus_mails(con, U, "Test", grenze=1, einzeln=True)
    pruefe("S8", "neueste Datei zuerst; eine immer scheiternde Datei hält den Rückstand nach drei Versuchen nicht mehr auf", gelesen == ["R2.pdf"] * 3 + ["R1.pdf", "R0.pdf"], gelesen)
    rg.vorlesen_nebenher = echt
    laeufe = []
    mab.abruf_auftraege, alt = (lambda: [(U, "rechnungen_abruf", "c@d.example")]), mab.abruf_auftraege
    mab._automatik_lauf_innen(lambda zweck: (mab.SimuliertesPostfach(), "c@d.example", None), None, False, lambda uid: laeufe.append(uid) or 0)
    mab.abruf_auftraege = alt
    pruefe("S9", "Rückstand wird auch ohne neue Mail abgebaut", laeufe == [U], laeufe)
    con.close()
    print(f"{sum(ERG)} von {len(ERG)} Prüfungen bestanden."); return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
