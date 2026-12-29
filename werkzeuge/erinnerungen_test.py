#!/usr/bin/env python3
"""Abholerinnerung (T26): Zeitpunkt, verschiedene Abholtage, Stornos, verschobene Termine, kein doppelter Versand, Fehlschläge, Testbetrieb.
Nur künstliche Daten, es wird nie eine echte Mail verschickt.   Aufruf: python3 werkzeuge/erinnerungen_test.py"""
import contextlib
import os
import sys
import tempfile
from datetime import datetime, timedelta

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
import auftraege as au  # noqa: E402
import datenbank as dbk  # noqa: E402
import erinnerungen as er  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import onlineshop as op  # noqa: E402

ERG = []
HEUTE = datetime(2027, 1, 1, 10, 0)
MORGEN, SPAETER = "2027-01-02", "2027-01-04"


def pruefe(nr, text, b, d=""):
    ERG.append(bool(b))
    print(("  OK     " if b else "  FEHLER ") + f"{nr} {text}" + ("" if b else f"  [{str(d)[:700]}]"))


def main():
    db = os.path.join(tempfile.mkdtemp(prefix="erinnerung-"), "t.db")
    dbk.einrichten(db)
    kb.init(db)
    op.init(db, "x", os.path.dirname(db), kb)
    con = op._db()
    with contextlib.suppress(Exception):
        au.struktur(con)
        con.commit()
    for spalte, art in (("unternehmen_id", "INTEGER DEFAULT 1"), ("storniert", "INTEGER DEFAULT 0"), ("abholstatus", "TEXT DEFAULT 'offen'")):
        dbk.spalte_ergaenzen(con, "kb_bestellungen", spalte, art)
    con.commit()
    zaehler = [100]

    def auftrag(tag=MORGEN, posten=(("Torte", "20 cm", 1, ""),), uid=1, **f):
        zaehler[0] += 1
        werte = {"quelle": "webshop", "fremd_id": str(zaehler[0]), "bestellnummer": str(zaehler[0]), "bestellt_am": "2026-12-20 09:00:00", "eingegangen_am": "2026-12-20 09:00:00",
                 "kunde_name": "Erika Test", "kunde_email": f"k{zaehler[0]}@example.invalid", "abholdatum": tag, "abholzeit": "", "unternehmen_id": uid, **f}
        nr = con.execute(f"INSERT INTO kb_bestellungen ({','.join(werte)}) VALUES ({','.join('?' * len(werte))})", tuple(werte.values())).lastrowid
        for p in posten:
            con.execute("INSERT INTO kb_posten (bestellung_id, produkt, variante, menge, abholdatum) VALUES (?,?,?,?,?)", (nr, *p))
        con.commit()
        return nr

    raus = []

    def senden(an, betreff, text, seite):
        raus.append((an, betreff, text, seite))

    def kaputt(*_):
        raise OSError("keine Verbindung zu k@example.invalid")

    def lauf(zeit=HEUTE, uid=1, wie=senden):
        raus.clear()
        er.verschicken(con, uid, wie, zeit)
        return [r[0] for r in raus]
    adresse = lambda nr: con.execute("SELECT kunde_email FROM kb_bestellungen WHERE id=?", (nr,)).fetchone()[0]      # noqa: E731
    ein = {**er.STANDARD, "an": "1"}

    a = auftrag()
    pruefe("E1", "ab Werk ausgeschaltet: keine Mail", lauf() == [] and er.einstellungen(con, 1)["an"] == 0)
    er.speichern(con, 1, ein)
    pruefe("E2", "vor der eingestellten Uhrzeit und spät am Abend keine Mail", lauf(HEUTE - timedelta(minutes=1)) == [] and lauf(HEUTE.replace(hour=21)) == [])
    pruefe("E3", "am Vortag zur Uhrzeit genau eine Mail", lauf() == [adresse(a)])
    pruefe("E4", "Text enthält Tag, Artikel, Nummer und keinen offenen Platzhalter", "Samstag, 2. Januar 2027" in raus[0][2] and "- 1 × Torte (20 cm)" in raus[0][2] and "101" in raus[0][2]
           and "{" not in raus[0][2] and "während unserer Öffnungszeiten" in raus[0][2], raus[0][2])
    pruefe("E5", "weitere Durchgänge schicken nichts doppelt", lauf() == [] and lauf(HEUTE + timedelta(hours=3)) == [])

    b = auftrag(posten=(("Torte", "", 1, ""), ("Pralinen", "24 Stück", 2, SPAETER)))
    eins = lauf()
    pruefe("E6", "zwei Abholtage: am ersten Vortag nur der erste Artikel", eins == [adresse(b)] and "Torte" in raus[0][2] and "Pralinen" not in raus[0][2])
    zwei = lauf(datetime(2027, 1, 3, 10, 0))
    pruefe("E7", "… und am zweiten Vortag eine eigene Mail mit dem anderen Artikel", zwei == [adresse(b)] and "- 2 × Pralinen (24 Stück)" in raus[0][2] and "Torte" not in raus[0][2])
    auftrag(posten=(("Torte", "", 1, SPAETER),))
    pruefe("E8", "Auftragstag ohne Artikel an diesem Tag: keine Mail", lauf() == [])

    auftrag(storniert=1), auftrag(abholstatus="abgeholt"), auftrag(status="erledigt"), auftrag(quelle="reservierung"), auftrag(tag=SPAETER), auftrag(tag=""), auftrag(tag="2027-01-01")
    pruefe("E9", "storniert, abgeholt, erledigt, Vitrine, anderer oder fehlender Tag: keine Mail", lauf() == [])
    auftrag(kunde_email=""), auftrag(kunde_email="keine Adresse"), auftrag(kunde_email="a@example.invalid\nBcc: b@example.invalid"), auftrag(kunde_email="a@example.invalid, b@example.invalid")
    pruefe("E10", "fehlende, ungültige oder mehrere Adressen: keine Mail", lauf() == [])
    auftrag(bestellt_am="2027-01-01 08:00:00")
    pruefe("E11", "am selben Tag bestellt: keine Erinnerung", lauf() == [])

    v = auftrag(tag=SPAETER)
    con.execute("UPDATE kb_bestellungen SET abholdatum=? WHERE id=?", (MORGEN, v))
    con.commit()
    pruefe("E12", "vorverlegter Termin: Erinnerung zum neuen Tag", lauf() == [adresse(v)])
    con.execute("UPDATE kb_bestellungen SET abholdatum='2027-01-08' WHERE id=?", (v,))
    con.commit()
    pruefe("E13", "danach verschoben: die Änderung selbst löst nichts aus, am neuen Vortag kommt eine Erinnerung", lauf() == [] and lauf(datetime(2027, 1, 7, 10, 0)) == [adresse(v)])

    f = auftrag()
    lauf(wie=kaputt)
    pruefe("E14", "Fehlschlag: nicht sofort wiederholt, nach der Pause schon", lauf(HEUTE + timedelta(minutes=5)) == [] and lauf(HEUTE + timedelta(minutes=25)) == [adresse(f)] and lauf(HEUTE + timedelta(hours=2)) == [])
    f = auftrag()
    for i in range(6):
        lauf(HEUTE + timedelta(minutes=30 * i), wie=kaputt)
    pruefe("E15", "dauerhafter Fehler: nach vier Versuchen Schluss", con.execute("SELECT versuche, status FROM shop_erinnerung_versand WHERE bestellung_id=?", (f,)).fetchone()[:] == (4, "fehler")
           and lauf(HEUTE + timedelta(hours=8)) == [])
    f = auftrag()

    def absturz(*_):
        raise KeyboardInterrupt
    with contextlib.suppress(KeyboardInterrupt):
        lauf(wie=absturz)
    pruefe("E16", "Absturz beim Verschicken: keine zweite Mail", lauf(HEUTE + timedelta(hours=4)) == [])
    s = auftrag()
    t = auftrag()

    def storniert_nebenher(an, *rest):
        senden(an, *rest)
        c = op._db()
        c.execute("UPDATE kb_bestellungen SET storniert=1 WHERE id=?", (t,))
        c.commit()
        c.close()
    pruefe("E17", "während des Durchgangs storniert: keine Mail mehr", lauf(wie=storniert_nebenher) == [adresse(s)])

    n = auftrag(kunde_name="<b>{artikel}</b>", posten=(("Torte <script>", "", 1, ""),), abholzeit="14:00")
    pruefe("E18", "Eingaben aus der Bestellung sind im HTML unschädlich, Platzhalter im Namen bleiben Text", lauf() == [adresse(n)] and "<script>" not in raus[0][3] and "&lt;script&gt;" in raus[0][3]
           and "Hallo <b>{artikel}</b>" in raus[0][2] and "14:00 Uhr" in raus[0][2])
    fremd = auftrag(uid=2)
    er.speichern(con, 2, {**ein, "betreff": "Zwei"})
    pruefe("E19", "Unternehmen getrennt", lauf() == [] and lauf(uid=2) == [adresse(fremd)] and raus[0][1] == "Zwei")

    def falsch(**w):
        try:
            er.speichern(con, 1, {**ein, **w})
        except op.Fehler:
            return True
        return False
    pruefe("E20", "falsche Eingaben abgewiesen", all((falsch(uhrzeit="05:00"), falsch(uhrzeit="21:30"), falsch(betreff=""), falsch(betreff="a\nBcc: x"), falsch(text="ohne alles"), falsch(text="{abholtag} {artikel} {x}"))))
    auftrag(tag=(op.jetzt().date() + timedelta(days=1)).isoformat())
    raus.clear()
    er.durchgang(op._db, lambda uid: contextlib.nullcontext(), senden, lambda: False)
    pruefe("E21", "Testbetrieb oder kein Mailkonto: es wird nichts verschickt und nichts als verschickt vermerkt", raus == []
           and not con.execute("SELECT 1 FROM shop_erinnerung_versand WHERE abholtag=?", ((op.jetzt().date() + timedelta(days=1)).isoformat(),)).fetchone())
    con.close()
    print(f"\n{sum(ERG)}/{len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
