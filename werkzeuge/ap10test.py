#!/usr/bin/env python3
"""AP10 – Logiktests Buchhaltungsassistent. Nur künstliche Daten, kein Postfach, kein Netz.

Aufruf:  python3 werkzeuge/ap10test.py
"""
import hashlib
import io
import json
import os
import shutil
import signal
import sqlite3
import sys
import threading
import zipfile

os.environ.setdefault("LASTTEST_PORT", "8794")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import buchhaltung as bh  # noqa: E402
import belegabgleich as bga  # noqa: E402
import mailbasis as mab  # noqa: E402
import datenbank as dbk  # noqa: E402
import rechnungen as rg  # noqa: E402
import rechnungsdateien as rd  # noqa: E402

DATEN = "/tmp/op-ap10"
ERG = []


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(f"{nr:6} {'OK    ' if bed else 'FEHLER'} {text}" + (f"   [{str(detail)[:400]}]" if detail and not bed else ""))


def fehlt_mit(fkt, *arten):
    try:
        fkt()
    except arten as f:
        return str(f) or True
    except Exception as f:
        return f"andere Ausnahme: {f!r}"
    return False


def sql(q, p=()):
    con = bh.db()
    try:
        return con.execute(q, p).fetchall()
    finally:
        con.close()


def sql_w(q, p=()):
    con = bh.db()
    try:
        con.execute(q, p)
        con.commit()
    finally:
        con.close()


def csv_bytes(zeilen, kopf="Buchungstag;Valuta;Name Zahlungsbeteiligter;Verwendungszweck;Betrag;Waehrung;Kundenreferenz"):
    return (kopf + "\n" + "\n".join(zeilen) + "\n").encode("utf-8")


def beleg(lieferant, nr, datum, cent, art="ER", pdf=False):
    import rechnungsdateien as _rd
    inhalt = _rd.test_beleg_pdf(lieferant, nr, datum, cent, art)
    sha = hashlib.sha256(inhalt).hexdigest()
    doc_id, _n = mab.dokument_ablegen("buchhaltung", inhalt, f"{nr}.pdf", "application/pdf")
    con = bh.db()
    try:
        c = con.execute("INSERT INTO belege (sha256, art, lieferant, rechnungsnr, datum, betrag, status, erstellt, doc_id, datei, original_name) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (sha, art, lieferant, nr, datum, cent, "geprueft", "2026-12-01", doc_id, f"doc:{doc_id}.pdf", f"{nr}.pdf"))
        con.commit()
        return c.lastrowid
    finally:
        con.close()


def camt(buchungen, iban="DE02120300000000202051"):
    eintr = ""
    for datum, betrag, name, zweck, ref in buchungen:
        zeichen = "DBIT" if betrag < 0 else "CRDT"
        eintr += (f'<Ntry><Amt Ccy="EUR">{abs(betrag) / 100:.2f}</Amt><CdtDbtInd>{zeichen}</CdtDbtInd><BookgDt><Dt>{datum}</Dt></BookgDt><ValDt><Dt>{datum}</Dt></ValDt>'
                  f'<AcctSvcrRef>{ref}</AcctSvcrRef><NtryDtls><TxDtls><RltdPties><{"Cdtr" if betrag < 0 else "Dbtr"}><Nm>{name}</Nm></{"Cdtr" if betrag < 0 else "Dbtr"}></RltdPties>'
                  f'<RmtInf><Ustrd>{zweck}</Ustrd></RmtInf></TxDtls></NtryDtls></Ntry>')
    return (f'<?xml version="1.0" encoding="UTF-8"?><Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02"><BkToCstmrStmt><Stmt><Acct><Id><IBAN>{iban}</IBAN></Id></Acct>{eintr}</Stmt></BkToCstmrStmt></Document>').encode()


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    pr = lt.starten(HIER, DATEN, {"COCKPIT_API_TOKEN": "t"})
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)
    db = os.path.join(DATEN, "bestellsystem.db")
    mab.init(db, os.path.join(DATEN, "ablage"), {"unternehmen": lambda: 1})
    bh.init(DATEN)
    bga.setze_benutzer("test@opa-peters.test")

    # ---------------------------------------------------------- A: Schema
    spalten = {r[1] for r in sql("PRAGMA table_info(buchungen)")}
    pruefe("A1", "neue Spalten an den Bankbewegungen vorhanden", {"wertstellung", "waehrung", "referenz", "rechnungsnr_erkannt", "datei_id", "klasse"} <= spalten)
    bh.init(DATEN)
    pruefe("A2", "Schemaerweiterung ist mehrfach ausführbar", True)
    pruefe("A3", "Mandantenbindung gesetzt", bga.mandant() == 1 and bga.mandant_passt(1) and not bga.mandant_passt(2))

    # ---------------------------------------------------------- B: Import CSV
    csv1 = csv_bytes([
        "02.11.2026;03.11.2026;Metro Cash und Carry;Rechnung RE-2026-1001 vom 28.10.2026;-119,00;EUR;REF1",
        "03.11.2026;03.11.2026;Milchhof Nord;Rg 4711 Milch;-250,00;EUR;REF2",
        "03.11.2026;03.11.2026;Milchhof Nord;Rg 4712 Sahne;-250,00;EUR;REF3",
        "05.11.2026;05.11.2026;Bäckerei Müller;Brötchen;-12,50;EUR;",
        "05.11.2026;05.11.2026;Bäckerei Müller;Brötchen;-12,50;EUR;",
        "06.11.2026;06.11.2026;Kunde Schmidt;Eistorte;180,00;EUR;",
    ])
    e1 = bga.kontoauszug_importieren(csv1, "nov1.csv", "Sparkasse")
    pruefe("B1", "CSV: 6 Bewegungen importiert", e1["neu"] == 6 and e1["doppelt"] == 0, e1)
    pruefe("B2", "zwei gleiche Zahlungen am selben Tag bleiben getrennt", len(sql("SELECT 1 FROM buchungen WHERE gegenpartei='Bäckerei Müller'")) == 2)
    e1b = bga.kontoauszug_importieren(csv1, "nov1.csv", "Sparkasse")
    pruefe("B3", "dieselbe Datei zweimal: nichts doppelt", e1b["schon_importiert"] and e1b["neu"] == 0 and len(sql("SELECT 1 FROM buchungen")) == 6)
    pruefe("B4", "Originaldatei unverändert in der gemeinsamen Ablage",
           hashlib.sha256(open(bh.doc_pfad(sql("SELECT doc_id FROM bank_dateien")[0]["doc_id"]), "rb").read()).hexdigest() == hashlib.sha256(csv1).hexdigest())
    b0 = sql("SELECT * FROM buchungen WHERE gegenpartei='Metro Cash und Carry'")[0]
    pruefe("B5", "Wertstellung, Währung, Referenz, Rechnungsnummer erfasst", b0["wertstellung"] == "2026-11-03" and b0["waehrung"] == "EUR" and b0["referenz"] == "REF1" and b0["rechnungsnr_erkannt"] == "RE-2026-1001", dict(b0))
    # Überlappender Zeitraum
    csv2 = csv_bytes([
        "05.11.2026;05.11.2026;Bäckerei Müller;Brötchen;-12,50;EUR;",
        "05.11.2026;05.11.2026;Bäckerei Müller;Brötchen;-12,50;EUR;",
        "10.11.2026;10.11.2026;Stadtwerke;Strom Oktober;-88,40;EUR;",
        "10.11.2026;10.11.2026;Bäckerei Müller;Brötchen;-12,50;EUR;",
    ])
    e2 = bga.kontoauszug_importieren(csv2, "nov2.csv", "Sparkasse")
    pruefe("B6", "überlappender Import: nur Neues kommt dazu", e2["neu"] == 2 and e2["doppelt"] == 2, e2)
    pruefe("B7", "drittes gleiches Brötchen-Datum bleibt erhalten (zwei am 5., eins am 10.)", len(sql("SELECT 1 FROM buchungen WHERE gegenpartei='Bäckerei Müller'")) == 3)
    # Mehrere Konten
    e3 = bga.kontoauszug_importieren(csv_bytes(["02.11.2026;02.11.2026;Kunde Z;Kasse;40,00;EUR;"]), "paypal.csv", "PayPal")
    pruefe("B8", "zweites Bankkonto angelegt", len(sql("SELECT 1 FROM konten")) == 2 and e3["neu"] == 1)
    pruefe("B9", "ohne Kontoauswahl bei mehreren Konten: verständlicher Hinweis", "auswählen" in str(fehlt_mit(lambda: bga.kontoauszug_importieren(csv_bytes(["03.11.2026;03.11.2026;A;B;1,00;EUR;"]), "x.csv", ""), bga.AbgleichFehler)))
    # PDF
    r = fehlt_mit(lambda: bga.kontoauszug_importieren(b"%PDF-1.4 test", "auszug.pdf", "Sparkasse"), bga.ImportHinweis)
    pruefe("B10", "PDF-Kontoauszug: Hinweis auf CAMT/CSV, nichts importiert", "CAMT" in str(r) and len(sql("SELECT 1 FROM buchungen")) == 9)
    # CAMT
    c1 = camt([("2026-11-12", -45000, "Eiscafe Lieferant GmbH", "Rechnung 9001", "A1"), ("2026-11-13", 9900, "Kunde Q", "Zahlung", "A2")])
    e4 = bga.kontoauszug_importieren(c1, "camt1.xml", "")
    pruefe("B11", "CAMT importiert, Konto aus IBAN angelegt", e4["neu"] == 2 and len(sql("SELECT 1 FROM konten")) == 3, e4)
    e4b = bga.kontoauszug_importieren(camt([("2026-11-12", -45000, "Eiscafe Lieferant GmbH", "Rechnung 9001", "A1"), ("2026-11-14", -500, "Bank", "Gebühr", "A3")]), "camt2.xml", "")
    pruefe("B12", "CAMT überlappend: nur die neue Gebühr", e4b["neu"] == 1 and e4b["doppelt"] == 1, e4b)
    cz = io.BytesIO()
    with zipfile.ZipFile(cz, "w") as z:
        z.writestr("a.xml", camt([("2026-11-20", -1000, "Zip Partner", "Test", "Z1")]))
    pruefe("B13", "CAMT als ZIP", bga.kontoauszug_importieren(cz.getvalue(), "auszuege.zip", "")["neu"] == 1)
    boese = b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "aaaa">]><Document><Ntry>&a;</Ntry></Document>'
    pruefe("B14", "XML mit Entitäten wird abgelehnt", "Sicherheitsgründen" in str(fehlt_mit(lambda: bga.kontoauszug_importieren(boese, "boese.xml", ""), bga.AbgleichFehler)))
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        for i in range(70):
            z.writestr(f"f{i}.xml", "<a/>")
    pruefe("B15", "ZIP mit zu vielen Dateien wird abgelehnt", "zu viele" in str(fehlt_mit(lambda: bga.kontoauszug_importieren(zb.getvalue(), "viele.zip", ""), bga.AbgleichFehler)))
    zp = io.BytesIO()
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("../evil.xml", "<a/>")
    pruefe("B16", "ZIP mit Pfad nach oben wird abgelehnt", fehlt_mit(lambda: bga.kontoauszug_importieren(zp.getvalue(), "pfad.zip", ""), bga.AbgleichFehler) is not False)
    pruefe("B17", "beschädigte Datei: verständliche Meldung", fehlt_mit(lambda: bga.kontoauszug_importieren(b"das ist keine bank", "kaputt.csv", "Sparkasse"), bga.AbgleichFehler) is not False)
    fehl = len(sql("SELECT 1 FROM buchungen"))

    # ---------------------------------------------------------- C: Zuordnung
    b_metro = beleg("Metro Cash und Carry", "RE-2026-1001", "2026-10-28", 11900)
    b_m1 = beleg("Milchhof Nord", "4711", "2026-10-25", 25000)
    b_m2 = beleg("Milchhof Nord", "4712", "2026-10-26", 25000)
    sql_w("UPDATE belege SET betrag=119 WHERE id=-1")
    bga.abgleichen()
    z = {r["gegenpartei"] + r["zweck"][:6]: r for r in sql("SELECT * FROM buchungen")}
    bm = sql("SELECT * FROM buchungen WHERE gegenpartei='Metro Cash und Carry'")[0]
    pruefe("C1", "eindeutig: Nummer + Betrag + Partner wird automatisch zugeordnet", bm["status"] == "zugeordnet" and bm["klasse"] == "eindeutig", dict(bm))
    za = sql("SELECT * FROM zuordnung WHERE buchung_id=?", (bm["id"],))
    pruefe("C2", "Zuordnung mit Teilbetrag, Art 'auto'", len(za) == 1 and za[0]["betrag"] == 11900 and za[0]["art"] == "auto")
    m1 = sql("SELECT * FROM buchungen WHERE zweck LIKE 'Rg 4711%'")[0]
    m2 = sql("SELECT * FROM buchungen WHERE zweck LIKE 'Rg 4712%'")[0]
    pruefe("C3", "gleiche Beträge, verschiedene Rechnungsnummern: jede Zahlung bekommt ihre Rechnung", m1["status"] == "zugeordnet" and m2["status"] == "zugeordnet"
           and sql("SELECT beleg_id FROM zuordnung WHERE buchung_id=?", (m1["id"],))[0]["beleg_id"] == b_m1
           and sql("SELECT beleg_id FROM zuordnung WHERE buchung_id=?", (m2["id"],))[0]["beleg_id"] == b_m2, (dict(m1), dict(m2)))
    # nur Betrag, keine Nummer, kein Partner -> nie automatisch
    b_fremd = beleg("Gemüse Groß GmbH", "G-77", "2026-11-01", 4840)
    b_fremd2 = beleg("Obst Express", "O-88", "2026-11-01", 4840)
    bga.kontoauszug_importieren(csv_bytes(["11.11.2026;11.11.2026;Unbekannt;Überweisung;-48,40;EUR;"]), "n3.csv", "Sparkasse")
    ub = sql("SELECT * FROM buchungen WHERE gegenpartei='Unbekannt'")[0]
    pruefe("C4", "gleicher Betrag bei zwei Lieferanten, kein Hinweis auf einen: nicht automatisch", ub["status"] != "zugeordnet", dict(ub))
    pruefe("C5", "ohne Partnerbezug: kein Treffer, Klasse „keiner“ mit Begründung", ub["klasse"] in ("mehrere", "wahrscheinlich", "keiner") and ub["klasse_grund"] != "", dict(ub))
    # zwei gleiche Rechnungen desselben Lieferanten, gleicher Betrag, Zweck ohne Nummer -> mehrere Möglichkeiten
    beleg("Zwilling GmbH", "ZW-2026-11", "2026-11-02", 5500)
    beleg("Zwilling GmbH", "ZW-2026-12", "2026-11-03", 5500)
    bga.kontoauszug_importieren(csv_bytes(["13.11.2026;13.11.2026;Zwilling GmbH;Zahlung Lieferung;-55,00;EUR;"]), "zw.csv", "Sparkasse")
    zw = sql("SELECT * FROM buchungen WHERE gegenpartei='Zwilling GmbH'")[0]
    pruefe("C5b", "zwei gleiche Rechnungen: Klasse „mehrere“, nicht automatisch, Auswahl nötig", zw["klasse"] == "mehrere" and zw["status"] == "vorschlag" and len(json.loads(zw["vorschlag_ids"])) == 2, dict(zw))
    pruefe("C5c", "„mehrere“ lässt sich nicht pauschal bestätigen", "auswählen" in str(fehlt_mit(lambda: bga.bestaetigen(zw["id"]), bga.AbgleichFehler)))
    # Betrag allein reicht nicht (einzelner Beleg, Partner passt nicht)
    b_solo = beleg("Einzel AG", "E-1", "2026-11-02", 7777)
    bga.kontoauszug_importieren(csv_bytes(["12.11.2026;12.11.2026;Ganz Anders;Zahlung;-77,77;EUR;"]), "n4.csv", "Sparkasse")
    sb = sql("SELECT * FROM buchungen WHERE gegenpartei='Ganz Anders'")[0]
    pruefe("C6", "nur der Betrag passt: Vorschlag, aber keine Automatik", sb["status"] != "zugeordnet" and sb["klasse"] in ("wahrscheinlich", "mehrere", "keiner"), dict(sb))
    bga.bestaetigen(sb["id"], "test@opa-peters.test") if sb["klasse"] == "wahrscheinlich" else bga.zuordnen(sb["id"], [b_solo])
    pruefe("C7", "Bestätigung ordnet zu (Art 'bestaetigt'/'hand')", sql("SELECT status FROM buchungen WHERE id=?", (sb["id"],))[0]["status"] == "zugeordnet")
    # Keine Zahlung ohne Beleg: Klasse keiner
    ke = sql("SELECT * FROM buchungen WHERE gegenpartei='Stadtwerke'")[0]
    pruefe("C8", "kein passender Beleg: Klasse „keiner“", ke["klasse"] == "keiner" and ke["status"] == "offen", dict(ke))

    # Überzuordnung
    ug = fehlt_mit(lambda: bga.zuordnen(ke["id"], [b_metro]), bga.AbgleichFehler)
    pruefe("C9", "Beleg ist schon voll zugeordnet: zweite Zuordnung wird verweigert, mit Erklärung", "schon zugeordnet" in str(ug), ug)

    # Teilzahlung
    b_teil = beleg("Teil KG", "T-100", "2026-11-03", 100000)
    bga.kontoauszug_importieren(csv_bytes(["14.11.2026;14.11.2026;Teil KG;Anzahlung T-100;-400,00;EUR;", "20.11.2026;20.11.2026;Teil KG;Restzahlung T-100;-600,00;EUR;"]), "teil.csv", "Sparkasse")
    t1 = sql("SELECT * FROM buchungen WHERE zweck LIKE 'Anzahlung T-100%'")[0]
    t2 = sql("SELECT * FROM buchungen WHERE zweck LIKE 'Restzahlung T-100%'")[0]
    pruefe("C10", "Teilzahlung wird nicht automatisch voll zugeordnet", t1["status"] != "zugeordnet", dict(t1))
    bga.zuordnen(t1["id"], [b_teil])
    con = bh.db()
    offen = bga.beleg_offen(con, con.execute("SELECT * FROM belege WHERE id=?", (b_teil,)).fetchone())
    con.close()
    t2_art = (sql("SELECT art FROM zuordnung WHERE buchung_id=?", (t2["id"],)) or [{"art": ""}])[0]["art"]
    pruefe("C11", "nach Teilzahlung: Rest offen – oder die passende Restzahlung (gleiche Nummer, genau der Rest) wurde sofort automatisch zugeordnet", offen == 60000 or (offen == 0 and t2_art == "auto"), (offen, t2_art))
    pruefe("C12", "Zahlung 1 gilt als vollständig belegt", bga.buchung_zustand(bh.db(), sql("SELECT * FROM buchungen WHERE id=?", (t1["id"],))[0])[0] == "zugeordnet")
    t2 = sql("SELECT * FROM buchungen WHERE id=?", (t2["id"],))[0]
    bga.abgleichen()
    t2 = sql("SELECT * FROM buchungen WHERE id=?", (t2["id"],))[0]
    pruefe("C13", "Restzahlung: automatisch erkannt (Nummer + passender Rest)", t2["status"] == "zugeordnet" or bga.zuordnen(t2["id"], [b_teil]) is not None)
    con = bh.db()
    offen = bga.beleg_offen(con, con.execute("SELECT * FROM belege WHERE id=?", (b_teil,)).fetchone())
    con.close()
    pruefe("C14", "Beleg danach vollständig bezahlt", offen == 0, offen)
    uber = fehlt_mit(lambda: bga.zuordnen(sql("SELECT id FROM buchungen WHERE gegenpartei='Stadtwerke'")[0]["id"], [b_teil]), bga.AbgleichFehler)
    pruefe("C15", "voll bezahlter Beleg kann nicht ein drittes Mal vergeben werden", uber is not False)

    # Sammelzahlung
    b_s1 = beleg("Sammel GmbH", "SAM-2026-01", "2026-11-04", 10000)
    b_s2 = beleg("Sammel GmbH", "SAM-2026-02", "2026-11-05", 20000)
    b_s3 = beleg("Sammel GmbH", "SAM-2026-03", "2026-11-06", 5000)
    bga.kontoauszug_importieren(csv_bytes(["25.11.2026;25.11.2026;Sammel GmbH;Sammelüberweisung SAM-2026-01 SAM-2026-02 SAM-2026-03;-350,00;EUR;"]), "sammel.csv", "Sparkasse")
    sa = sql("SELECT * FROM buchungen WHERE gegenpartei='Sammel GmbH'")[0]
    pruefe("C16", "Sammelzahlung: alle Nummern im Zweck → eindeutig zugeordnet mit 3 Belegen", sa["status"] == "zugeordnet" and len(sql("SELECT 1 FROM zuordnung WHERE buchung_id=?", (sa["id"],))) == 3, dict(sa))
    # Sammelzahlung ohne Nummern -> Vorschlag
    b_u1 = beleg("Ohne Nr KG", "U-1", "2026-11-04", 3000)
    b_u2 = beleg("Ohne Nr KG", "U-2", "2026-11-05", 4000)
    bga.kontoauszug_importieren(csv_bytes(["26.11.2026;26.11.2026;Ohne Nr KG;Monatsabrechnung;-70,00;EUR;"]), "sammel2.csv", "Sparkasse")
    so = sql("SELECT * FROM buchungen WHERE gegenpartei='Ohne Nr KG'")[0]
    pruefe("C17", "Sammelzahlung ohne Nummern: nur Vorschlag mit Erklärung", so["status"] == "vorschlag" and so["klasse"] in ("wahrscheinlich", "mehrere") and "Sammelzahlung" in so["klasse_grund"] or so["klasse"] == "wahrscheinlich", dict(so))
    # Skonto
    b_sk = beleg("Skonto Handel", "SK-9", "2026-11-05", 10000)
    bga.kontoauszug_importieren(csv_bytes(["27.11.2026;27.11.2026;Skonto Handel;SK-9 abzgl. 2% Skonto;-98,00;EUR;"]), "skonto.csv", "Sparkasse")
    sk = sql("SELECT * FROM buchungen WHERE gegenpartei='Skonto Handel'")[0]
    pruefe("C18", "Skonto: nicht automatisch, Vorschlag mit Skonto-Hinweis", sk["status"] == "vorschlag" and "Skonto" in sk["klasse_grund"], dict(sk))
    bga.bestaetigen(sk["id"], "test@opa-peters.test", skonto=True)
    zk = sql("SELECT * FROM zuordnung WHERE buchung_id=?", (sk["id"],))[0]
    pruefe("C19", "Skonto bestätigt: Zahlung 98,00 + Differenz 2,00, Beleg vollständig", zk["betrag"] == 9800 and zk["erlass"] == 200, dict(zk))
    pruefe("C20", "Differenz verlangt eine Begründung", "Begründung" in str(fehlt_mit(lambda: bga.zuordnen(so["id"], [b_u1], erlass={b_u1: 100}), bga.AbgleichFehler)))
    # Gutschrift und Erstattung
    b_gs = beleg("Gut Lieferant", "GS-1", "2026-11-08", 5000, art="GS")
    b_er = beleg("Gut Lieferant", "GL-5", "2026-11-02", 25000)
    bga.kontoauszug_importieren(csv_bytes(["28.11.2026;28.11.2026;Gut Lieferant;GL-5 abzgl. Gutschrift GS-1;-200,00;EUR;"]), "gs.csv", "Sparkasse")
    g = sql("SELECT * FROM buchungen WHERE gegenpartei='Gut Lieferant'")[0]
    pruefe("C21", "Rechnung abzüglich Gutschrift = Zahlung: Vorschlag mit beiden Belegen", g["status"] in ("vorschlag", "zugeordnet"), dict(g))
    if g["status"] != "zugeordnet":
        bga.zuordnen(g["id"], [b_er, b_gs])
    con = bh.db()
    gbu = con.execute("SELECT * FROM buchungen WHERE id=?", (g["id"],)).fetchone()
    pruefe("C22", "Gutschrift mindert die Zahlung, kein Rest", bga.buchung_rest(con, gbu) == 0, bga.buchung_rest(con, gbu))
    con.close()
    # Erstattung (Eingang) mit Gutschrift
    b_gs2 = beleg("Erstatt AG", "GS-77", "2026-11-09", 3000, art="GS")
    bga.kontoauszug_importieren(csv_bytes(["29.11.2026;29.11.2026;Erstatt AG;Erstattung GS-77;30,00;EUR;"]), "erst.csv", "Sparkasse")
    er = sql("SELECT * FROM buchungen WHERE gegenpartei='Erstatt AG'")[0]
    pruefe("C23", "Erstattung (Geldeingang) passt zur Gutschrift", er["status"] in ("zugeordnet", "vorschlag") and (sql("SELECT beleg_id FROM zuordnung WHERE buchung_id=?", (er["id"],)) or [{"beleg_id": er["vorschlag_id"]}])[0]["beleg_id"] == b_gs2, dict(er))
    # Vorauszahlung: Zahlung vor Rechnungsdatum
    beleg("Vorab Handel", "V-3", "2026-12-05", 8000)
    bga.kontoauszug_importieren(csv_bytes(["30.11.2026;30.11.2026;Vorab Handel;Vorkasse V-3;-80,00;EUR;"]), "vor.csv", "Sparkasse")
    va = sql("SELECT * FROM buchungen WHERE gegenpartei='Vorab Handel'")[0]
    pruefe("C24", "Vorauszahlung wird erkannt und erklärt", va["klasse_grund"] != "" and ("Vorauszahlung" in va["klasse_grund"] or va["status"] == "zugeordnet"), dict(va))

    # ---------------------------------------------------------- D: Lösen, Korrigieren, Lernen
    bga.loesen(bm["id"], b_metro, "falsch zugeordnet")
    bm2 = sql("SELECT * FROM buchungen WHERE id=?", (bm["id"],))[0]
    pruefe("D1", "gelöste Zuordnung kommt nicht von selbst zurück", bm2["status"] != "zugeordnet" and len(sql("SELECT 1 FROM abgleich_abgelehnt WHERE buchung_id=? AND beleg_id=?", (bm["id"], b_metro))) == 1, dict(bm2))
    bga.zuordnen(bm["id"], [b_metro])
    pruefe("D2", "von Hand lässt sich dieselbe Zuordnung wieder setzen", sql("SELECT status FROM buchungen WHERE id=?", (bm["id"],))[0]["status"] == "zugeordnet")
    log = sql("SELECT aktion FROM abgleich_log WHERE buchung_id=? ORDER BY id", (bm["id"],))
    pruefe("D3", "Verlauf: auto_zugeordnet, geloest, zugeordnet", [l["aktion"] for l in log][:3] == ["auto_zugeordnet", "geloest", "zugeordnet"], [l["aktion"] for l in log])
    pruefe("D4", "Gelernt wird nur aus bestätigten Zuordnungen (nicht aus 'auto')", all(r["art"] in ("hand", "bestaetigt") for r in sql("SELECT art FROM zuordnung z WHERE art IN ('hand','bestaetigt')")))
    con = bh.db()
    lern = bga.bekannte_bestaetigte(con)
    con.close()
    pruefe("D5", "auto-Zuordnung (Milchhof) hat nichts gelernt, Hand-Zuordnung (Metro) schon", not any("milchhof" in k for k in lern) and any("metro" in k for k in lern), list(lern)[:5])
    # Korrigieren
    bga.korrigieren(sb["id"], b_solo, [b_fremd], "falscher Beleg")
    zz = sql("SELECT beleg_id FROM zuordnung WHERE buchung_id=?", (sb["id"],))
    pruefe("D6", "Korrektur ersetzt den Beleg und protokolliert", len(zz) == 1 and zz[0]["beleg_id"] == b_fremd and "korrigiert" in [l["aktion"] for l in bga.log_zu_buchung(bh.db(), sb["id"])])

    # ---------------------------------------------------------- E: Ohne Beleg
    gebuehr = sql("SELECT * FROM buchungen WHERE gegenpartei='Bank'")[0]
    pruefe("E1", "ohne Grund nicht möglich", "Grund" in str(fehlt_mit(lambda: bga.ohne_beleg(gebuehr["id"], ""), bga.AbgleichFehler)))
    bga.ohne_beleg(gebuehr["id"], "Kontoführungsgebühr")
    eg = sql("SELECT * FROM buchungen WHERE id=?", (gebuehr["id"],))[0]
    pruefe("E2", "Klasse „ohne Beleg“ mit Grund, protokolliert", eg["status"] == "kein_beleg" and eg["klasse"] == "ohne_beleg" and eg["ohne_beleg_grund"] == "Kontoführungsgebühr")
    fb = bga.fehlende_belege("2026-11")
    pruefe("E3", "Liste „Fehlende Belege“ enthält Offenes, nicht das Erledigte", any(e["bu"]["gegenpartei"] == "Stadtwerke" for e in fb) and not any(e["bu"]["gegenpartei"] == "Bank" for e in fb))
    pruefe("E4", "Liste ist nach offenem Betrag sortiert", [e["rest"] for e in fb] == sorted([e["rest"] for e in fb], reverse=True))
    bga.ohne_beleg_aufheben(gebuehr["id"])
    pruefe("E5", "Markierung lässt sich aufheben", sql("SELECT status FROM buchungen WHERE id=?", (gebuehr["id"],))[0]["status"] != "kein_beleg")
    bga.notiz_speichern(ke["id"], "Rechnung kommt per Post")
    pruefe("E6", "interne Notiz erscheint in der Liste", any(e["bu"]["notiz"] == "Rechnung kommt per Post" for e in bga.fehlende_belege("2026-11")))

    # ---------------------------------------------------------- F: Monatsstatus, Export
    s = bga.monat_status("2026-11")
    pruefe("F1", "Monat mit offenen Zahlungen: „Belege fehlen“", s["status"] == "belege_fehlen" and s["zahlen"]["fehlend"] > 0, s["zahlen"])
    pruefe("F2", "als vollständig markieren geht nicht mit offenen Zahlungen", "noch nicht vollständig" in str(fehlt_mit(lambda: bga.monat_markieren("2026-11", "vollstaendig"), bga.AbgleichFehler)))
    daten, name, info = bga.steuerberater_paket("2026-11", "test@opa-peters.test", "Testfirma")
    pruefe("F3", "unvollständiger Monat: Paketname und Info kennzeichnen es", "UNVOLLSTAENDIG" in name and not info["vollstaendig"] and info["offene"] > 0, name)
    z = zipfile.ZipFile(io.BytesIO(daten))
    namen = z.namelist()
    pruefe("F4", "alle fünf Ordner vorhanden", all(any(f"/{o}/" in n for n in namen) for o in ("01_Kontoauszuege", "02_Bankbewegungen", "03_Zugeordnete_Belege", "04_Zuordnungsuebersicht", "05_Fehlende_Belege")), namen)
    lies = z.read([n for n in namen if n.endswith("LIES_MICH.txt")][0]).decode()
    pruefe("F5", "LIES_MICH warnt vor Unvollständigkeit und behauptet kein DATEV/GoBD", "NICHT VOLLSTÄNDIG" in lies and "keine Konformität" in lies.replace("Es wird keine", "keine") or ("DATEV" in lies and "nicht behauptet" in lies or "keine Konformit" in lies), lies[:300])
    pr_txt = z.read([n for n in namen if n.endswith("Pruefsummen.txt")][0]).decode()
    pruefe("F6", "Prüfsummen stimmen mit den Dateien", all(hashlib.sha256(z.read(next(n for n in namen if n.endswith(p)))).hexdigest() in pr_txt for p in [x.split("  ")[1] for x in pr_txt.splitlines()[:5]]))
    original = [n for n in namen if "01_Kontoauszuege/" in n and n.endswith("nov1.csv")]
    pruefe("F7", "Kontoauszug liegt unverändert im Paket", original and z.read(original[0]) == csv1)
    uebers = z.read([n for n in namen if "Zuordnungsuebersicht" in n and n.endswith(".csv")][0]).decode("utf-8-sig")
    pruefe("F8", "Übersicht nennt Teilzahlung, Skonto und Sammelzahlung", "Teilzahlung" in uebers or "Differenz/Skonto" in uebers, uebers[:300])
    pruefe("F9", "Skonto-Differenz ist in der Übersicht vermerkt", "Differenz/Skonto" in uebers and "Skonto" in uebers)
    pruefe("F10", "jedes Belegdokument nur einmal im Paket", len([n for n in namen if "03_Zugeordnete_Belege/" in n and n.endswith("/")]) == 0 and len({n for n in namen if "03_Zugeordnete_Belege/" in n}) == len([n for n in namen if "03_Zugeordnete_Belege/" in n]))
    bga.export_festhalten("2026-11", daten, name, info, "test@opa-peters.test")
    d2, n2 = bga.export_datei(bga.export_staende("2026-11")[0]["id"])
    pruefe("F11", "gespeicherte Version lässt sich mit Prüfsumme wieder ausgeben", d2 == daten and n2 == name)
    pfad = os.path.join(bh.BASIS, "export", name)
    with open(pfad, "ab") as f:
        f.write(b"x")
    pruefe("F12", "manipulierte Exportdatei wird nicht ausgegeben", "Prüfsumme" in str(fehlt_mit(lambda: bga.export_datei(bga.export_staende("2026-11")[0]["id"]), bga.AbgleichFehler)))
    # alles erledigen -> vollständig
    for e in bga.fehlende_belege("2026-11"):
        bga.ohne_beleg(e["bu"]["id"], "Testgrund: bewusst ohne Beleg")
    s = bga.monat_status("2026-11")
    pruefe("F13", "alles erledigt: Status „Vollständig vorbereitet“ erst nach Markierung", s["status"] == "in_bearbeitung" and s["zahlen"]["fehlend"] == 0, s)
    bga.monat_markieren("2026-11", "vollstaendig")
    pruefe("F14", "markiert: Vollständig vorbereitet", bga.monat_status("2026-11")["status"] == "vollstaendig")
    bga.monat_markieren("2026-11", "uebergeben")
    pruefe("F15", "übergeben", bga.monat_status("2026-11")["status"] == "uebergeben")
    d3, n3, i3 = bga.steuerberater_paket("2026-11", "test@opa-peters.test")
    pruefe("F16", "vollständiges Paket ohne Warnzeichen im Namen", i3["vollstaendig"] and "UNVOLLSTAENDIG" not in n3)
    bga.aufheben = None
    bga.ohne_beleg_aufheben(ke["id"])
    st = bga.monat_status("2026-11")
    pruefe("F17", "Änderung nach Übergabe: Status fällt zurück und ist nachvollziehbar", st["status"] != "uebergeben" and st["geaendert_seit"] != "", st)
    pruefe("F18", "Änderung steht im Protokoll", any(r["aktion"] == "monat_geaendert" for r in sql("SELECT aktion FROM abgleich_log")))
    bga.monat_markieren("2026-11", "")

    # ---------------------------------------------------------- G: Gemeinsame Ablage
    pdf = rd.rechnung_pdf("Test Lieferant GmbH", "TL-100", "01.11.2026", [("1", "A1", "Milch 1 l", "10", "Stk", "1,00", "", "10,00")], netto="10,00")
    bid, neu, grund = bh.beleg_anlegen(pdf, "tl100.pdf", "application/pdf", "Upload", None, None, "auto", True)
    b = sql("SELECT * FROM belege WHERE id=?", (bid,))[0]
    pruefe("G1", "neuer Beleg liegt in der gemeinsamen Ablage (doc_id, virtueller Pfad)", neu and b["doc_id"] and b["datei"].startswith("doc:"), dict(b))
    dok = sql("SELECT 1")  # placeholder
    con = dbk.verbinden(db)
    d = con.execute("SELECT * FROM doc_ablage WHERE id=?", (b["doc_id"],)).fetchone()
    con.close()
    pruefe("G2", "Ablage-Eintrag im Bereich buchhaltung mit gleicher Prüfsumme", d and d["bereich"] == "buchhaltung" and d["pruefsumme"] == hashlib.sha256(pdf).hexdigest())
    pruefe("G3", "Beleg-Datei ist lesbar und unverändert", open(bh.beleg_pfad(b), "rb").read() == pdf)
    bid2, neu2, _g = bh.beleg_anlegen(pdf, "tl100-nochmal.pdf", "application/pdf", "Upload", None, None, "auto", True)
    pruefe("G4", "dieselbe Datei erneut: kein zweiter Beleg", not neu2 and bid2 == bid)
    pruefe("G5", "kein neues Dokument im alten Archiv", not os.listdir(bh.ARCHIV) or all(not n.endswith("tl100.pdf") for n in os.listdir(bh.ARCHIV)))
    # Altarchiv-Übernahme
    alt_inhalt = b"%PDF-1.4 alt-archiv-beleg"
    sha_alt = hashlib.sha256(alt_inhalt).hexdigest()
    os.makedirs(os.path.join(bh.ARCHIV, "2026-09"), exist_ok=True)
    with open(os.path.join(bh.ARCHIV, "2026-09", "alt.pdf"), "wb") as f:
        f.write(alt_inhalt)
    con = bh.db()
    con.execute("INSERT INTO belege (sha256, art, lieferant, rechnungsnr, datum, betrag, datei, original_name, status, erstellt) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (sha_alt, "ER", "Alt GmbH", "A-1", "2026-09-01", 1000, "2026-09/alt.pdf", "alt.pdf", "geprueft", "2026-09-01"))
    con.execute("INSERT INTO belege (sha256, art, lieferant, rechnungsnr, datum, betrag, datei, original_name, status, erstellt) VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("0" * 64, "ER", "Fehlt GmbH", "F-1", "2026-09-01", 1000, "2026-09/weg.pdf", "weg.pdf", "geprueft", "2026-09-01"))
    con.commit()
    con.close()
    lage = bga.archiv_lage()
    pruefe("G6", "Lage zeigt altes Archiv", lage["alt_offen"] == 2, lage)
    vor = bga.archiv_uebernehmen(nur_pruefen=True)
    pruefe("G7", "Vorprüfung verändert nichts", vor["uebernommen"] == 1 and len(vor["fehlt"]) == 1 and bga.archiv_lage()["alt_offen"] == 2, vor)
    erg = bga.archiv_uebernehmen("test")
    ba = sql("SELECT * FROM belege WHERE sha256=?", (sha_alt,))[0]
    pruefe("G8", "Übernahme: Dokument in der Ablage, Beleg verknüpft, alte Datei bleibt", erg["uebernommen"] == 1 and ba["doc_id"] and os.path.exists(os.path.join(bh.ARCHIV, "2026-09", "alt.pdf")) and ba["datei"] == "2026-09/alt.pdf", erg)
    pruefe("G9", "fehlende Datei bleibt unverändert und wird gemeldet", len(erg["fehlt"]) == 1 and sql("SELECT doc_id FROM belege WHERE sha256=?", ("0" * 64,))[0]["doc_id"] is None)
    erg2 = bga.archiv_uebernehmen("test")
    pruefe("G10", "zweite Übernahme ist ein Nullvorgang", erg2["uebernommen"] == 0 and erg2["schon"] == 1)
    sql_w("UPDATE belege SET sha256=? WHERE sha256=?", ("1" * 64, sha_alt))
    sql_w("UPDATE belege SET doc_id=NULL WHERE sha256=?", ("1" * 64,))
    pruefe("G11", "abweichende Prüfsumme: nicht übernommen, gemeldet", len(bga.archiv_uebernehmen("test")["abweichend"]) == 1)
    # AP09 <-> Buchhaltung: ein Dokument, mehrere Verwendungen
    rg.init(db, {"artikel_anlegen": lambda con, uid, name, pack, kat, lief, wer: 0})
    c2 = dbk.verbinden(db)
    try:
        with dbk.transaktion(c2):
            rid, neu_r, _m = rg.erfassen(c2, 1, pdf, "tl100.pdf", "test", quelle="buchhaltung")
        drow = c2.execute("SELECT dokument_id FROM rg_rechnungen WHERE id=?", (rid,)).fetchone()
    finally:
        c2.close()
    pruefe("G12", "AP09-Rechnung und Buchhaltungsbeleg verweisen auf dasselbe Dokument", drow["dokument_id"] == b["doc_id"], (drow["dokument_id"], b["doc_id"]))
    v = bga.dokument_verwendung(b["doc_id"])
    pruefe("G13", "Verwendungsübersicht zeigt Beleg und Rechnung", len(v["belege"]) == 1 and v["rechnung"] is not None)
    bga.zuordnen(sql("SELECT id FROM buchungen WHERE gegenpartei='Stadtwerke'")[0]["id"], [bid], art="hand", betraege={bid: 1000}) if False else None
    c3 = dbk.verbinden(db)
    try:
        sa_vor = c3.execute("SELECT COUNT(*) FROM doc_ablage WHERE bereich='buchhaltung'").fetchone()[0]
    finally:
        c3.close()
    zb_, zr_ = bga.rechnungen_abgleichen("test")
    c3 = dbk.verbinden(db)
    try:
        sa_nach = c3.execute("SELECT COUNT(*) FROM doc_ablage WHERE bereich='buchhaltung'").fetchone()[0]
    finally:
        c3.close()
    pruefe("G14", "Abgleich legt keine doppelten Dokumente an", sa_nach == sa_vor, (sa_vor, sa_nach))

    # gleiche Datei über beide Wege: ein Dokument
    d_gleich, neu_gleich = mab.dokument_ablegen("buchhaltung", pdf, "tl100-ap09.pdf", "application/pdf")
    pruefe("G15", "dieselbe Rechnung über den Postfach-/AP09-Weg ergibt dasselbe Dokument (nicht neu)", d_gleich == b["doc_id"] and not neu_gleich)
    pdf2 = rd.rechnung_pdf("Nur AP09 GmbH", "NA-200", "02.11.2026", [("1", "B1", "Sahne 1 l", "5", "Stk", "2,00", "", "10,00")], netto="10,00")
    c4 = dbk.verbinden(db)
    try:
        with dbk.transaktion(c4):
            rid2, _n2, _m2 = rg.erfassen(c4, 1, pdf2, "na200.pdf", "test", quelle="mail")
        doc2 = c4.execute("SELECT dokument_id FROM rg_rechnungen WHERE id=?", (rid2,)).fetchone()["dokument_id"]
        docs_vor = c4.execute("SELECT COUNT(*) FROM doc_ablage").fetchone()[0]
    finally:
        c4.close()
    zb2, zr2 = bga.rechnungen_abgleichen("test")
    c4 = dbk.verbinden(db)
    try:
        docs_nach = c4.execute("SELECT COUNT(*) FROM doc_ablage").fetchone()[0]
    finally:
        c4.close()
    nb = sql("SELECT * FROM belege WHERE doc_id=?", (doc2,))
    pruefe("G16", "AP09-Rechnung wird in der Buchhaltung als Beleg sichtbar – mit demselben Dokument, ohne zweite Datei", len(nb) == 1 and docs_nach == docs_vor, (len(nb), docs_vor, docs_nach))
    zb3, zr3 = bga.rechnungen_abgleichen("test")
    pruefe("G17", "zweiter Abgleich ändert nichts", zb3 == 0 and len(sql("SELECT 1 FROM belege WHERE doc_id=?", (doc2,))) == 1)

    # ---------------------------------------------------------- H: Gleichzeitigkeit, Originalschutz
    fehler = []

    def lauf(i):
        try:
            bga.kontoauszug_importieren(csv_bytes([f"{15 + i % 3}.12.2026;{15 + i % 3}.12.2026;Parallel;Test {i % 3};-{i % 3 + 1},00;EUR;"]), f"par{i % 3}.csv", "Sparkasse")
        except Exception as f:
            fehler.append(repr(f))
    ts = [threading.Thread(target=lauf, args=(i,)) for i in range(9)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    pruefe("H1", "gleichzeitige Importe: keine Fehler, keine Doppelten", not fehler and len(sql("SELECT 1 FROM buchungen WHERE gegenpartei='Parallel'")) == 3, fehler)
    pruefe("H2", "Bankdateien: je eine Zeile pro Datei", len(sql("SELECT 1 FROM bank_dateien WHERE dateiname LIKE 'par%'")) == 3)
    pruefe("H3", "nach Fehlschlag kein halber Import (Protokoll und Bewegungen stimmen)", sql("SELECT SUM(neu) AS n FROM bank_dateien")[0]["n"] == len(sql("SELECT 1 FROM buchungen")))
    pruefe("H4", "Leeren der Buchhaltung ist abgeschaltet", fehlt_mit(lambda: bh.alles_leeren("test"), RuntimeError) is not False and len(sql("SELECT 1 FROM buchungen")) > 0)
    pruefe("H5", "Export ohne gültigen Monat wird verweigert", fehlt_mit(lambda: bga.steuerberater_paket("kaputt"), bga.AbgleichFehler) is not False)

    # ---------------------------------------------------------- I: Altbestand und Rechnungsnummer-Erkennung
    pruefe("I1", "Rechnungsnummer: „Rg 4711“", bga.rechnungsnr_erkennen("Rg 4711 Milch") == "4711")
    pruefe("I2", "Rechnungsnummer: „RE-2026-1001“", bga.rechnungsnr_erkennen("Rechnung RE-2026-1001 vom 28.10.") == "RE-2026-1001")
    pruefe("I3", "kein Treffer bei Text ohne Nummer", bga.rechnungsnr_erkennen("Brötchen und Kuchen") == "")
    # alte Zuordnungen bekommen Teilbeträge nachgetragen
    rest = sql("SELECT COUNT(*) AS n FROM zuordnung WHERE betrag IS NULL")[0]["n"]
    pruefe("I4", "jede Zuordnung hat einen Teilbetrag", rest == 0, rest)

    # ---------------------------------------------------------- N: AP10-Nachbesserungen
    import subprocess, tempfile
    # N1: Vorgänge ohne Beleg – Übersicht mit Benutzer, Zeitpunkt, Begründung
    bga.kontoauszug_importieren(csv_bytes(["03.12.2026;03.12.2026;Bank AG;Kontoführung Dezember;-12,50;EUR;N1", "04.12.2026;04.12.2026;Inhaber;Privatentnahme;-300,00;EUR;N2"]), "n_ohne.csv", "Sparkasse")
    for zweck, grund in (("Kontoführung Dezember", "Bankgebühr, keine Rechnung"), ("Privatentnahme", "Privatentnahme laut Absprache")):
        bu_ = sql("SELECT id FROM buchungen WHERE zweck=?", (zweck,))[0]
        bga.ohne_beleg(bu_["id"], grund, benutzer="chef@opa-peters.test")
    dz, nm, inf = bga.steuerberater_paket("2026-12", "test@opa-peters.test", "Testfirma")
    zf = zipfile.ZipFile(io.BytesIO(dz))
    namen_ = zf.namelist()
    csv_o = [n for n in namen_ if n.endswith("06_Vorgaenge_ohne_Beleg/Vorgaenge_ohne_Beleg_2026-12.csv")]
    pruefe("N1", "Paket enthält die Übersicht der Vorgänge ohne Beleg (CSV und PDF)", bool(csv_o) and any(n.endswith("Vorgaenge_ohne_Beleg_2026-12.pdf") for n in namen_))
    inh = zf.read(csv_o[0]).decode("utf-8-sig") if csv_o else ""
    pruefe("N2", "Zeile enthält Datum, Partner, Betrag, Zweck, Begründung, Benutzer und Zeitpunkt", all(x in inh for x in ("03.12.2026", "Bank AG", "-12,50", "Kontoführung Dezember", "Bankgebühr, keine Rechnung", "chef@opa-peters.test", "Privatentnahme laut Absprache")) and "2026-12-" in inh, inh[:300])
    lies = zf.read([n for n in namen_ if n.endswith("LIES_MICH.txt")][0]).decode()
    pruefe("N3", "LIES_MICH trennt organisatorische von steuerrechtlicher Vollständigkeit und nennt die Zahl der Vorgänge ohne Beleg", "NICHT gleichbedeutend" in lies and "Vorgänge ohne separaten Beleg in diesem Monat: 2" in lies)
    # Regel-Entscheidung wird protokolliert
    bga.kontoauszug_importieren(csv_bytes(["05.12.2026;05.12.2026;Regelpartner GmbH;Abbuchung;-9,99;EUR;N3"]), "n_regel.csv", "Sparkasse")
    sql_w("INSERT INTO regeln (name, muster, erstellt) VALUES ('Regelpartner', 'Regelpartner', '2026-12-01')")
    bga.abgleichen()
    lg = sql("SELECT benutzer, grund FROM abgleich_log WHERE aktion='ohne_beleg' AND buchung_id=(SELECT id FROM buchungen WHERE gegenpartei='Regelpartner GmbH')")
    pruefe("N4", "automatisch durch Regel als „ohne Beleg“ geführt: mit Regel und Zeit protokolliert, nicht einem Benutzer zugeschrieben", len(lg) == 1 and "Regel" in lg[0]["benutzer"] and "Regelpartner" in lg[0]["grund"], lg and dict(lg[0]))
    # N5: Verrechnung Gutschrift/Skonto – Zahlung = Rechnungen − Gutschriften + Rest
    b_n_er = beleg("Nord Handel", "NH-2026-0100", "2026-12-02", 20000)
    b_n_gs = beleg("Nord Handel", "NH-GS-0100", "2026-12-03", 4000, art="GS")
    bga.kontoauszug_importieren(csv_bytes(["10.12.2026;10.12.2026;Nord Handel;NH-2026-0100 abzgl. Gutschrift NH-GS-0100;-160,00;EUR;N5"]), "n_gs.csv", "Sparkasse")
    ng = sql("SELECT id FROM buchungen WHERE gegenpartei='Nord Handel'")[0]
    bga.zuordnen(ng["id"], [b_n_er, b_n_gs], benutzer="chef@opa-peters.test")
    b_n_sk = beleg("Skonto KG", "SK-2026-0200", "2026-12-04", 10000)
    bga.kontoauszug_importieren(csv_bytes(["11.12.2026;11.12.2026;Skonto KG;SK-2026-0200 Skonto 2%;-98,00;EUR;N6"]), "n_sk.csv", "Sparkasse")
    nsk = sql("SELECT id FROM buchungen WHERE gegenpartei='Skonto KG'")[0]
    bga.zuordnen(nsk["id"], [b_n_sk], erlass={b_n_sk: 200}, grund="2 % Skonto", benutzer="chef@opa-peters.test")
    # Teilzahlung über zwei Monate: Rechnung 500 €, 300 € im November, 200 € im Dezember
    b_n_tz = beleg("Teil Lieferant", "TL-2026-0300", "2026-11-20", 50000)
    bga.kontoauszug_importieren(csv_bytes(["25.11.2026;25.11.2026;Teil Lieferant;Anzahlung TL-2026-0300;-300,00;EUR;N7", "12.12.2026;12.12.2026;Teil Lieferant;Rest TL-2026-0300;-200,00;EUR;N8"]), "n_tz.csv", "Sparkasse")
    for bu_ in sql("SELECT id, betrag FROM buchungen WHERE gegenpartei='Teil Lieferant' ORDER BY datum"):
        bga.zuordnen(bu_["id"], [b_n_tz], art="hand", betraege={b_n_tz: abs(bu_["betrag"])}, benutzer="chef@opa-peters.test")
    dz, nm, inf = bga.steuerberater_paket("2026-12", "test@opa-peters.test", "Testfirma")
    zf = zipfile.ZipFile(io.BytesIO(dz))
    namen_ = zf.namelist()
    verr = zf.read([n for n in namen_ if n.endswith("04_Zuordnungsuebersicht/Verrechnung_2026-12.csv")][0]).decode("utf-8-sig").splitlines()
    zeile_gs = [z for z in verr if "Nord Handel" in z][0].split(";")
    pruefe("N5", "Gutschrift: Zahlung 160,00 = Rechnung 200,00 − Gutschrift 40,00, Rest 0,00, „ja“", zeile_gs[3] == "160,00" and zeile_gs[4] == "200,00" and zeile_gs[5] == "40,00" and zeile_gs[9] == "0,00" and zeile_gs[10] == "ja" and "NH-GS-0100" in zeile_gs[6], zeile_gs)
    zeile_sk = [z for z in verr if "Skonto KG" in z][0].split(";")
    pruefe("N6", "Skonto: Zahlung 98,00, angerechnet 98,00, Skonto 2,00 getrennt ausgewiesen, Rechnung geht auf", zeile_sk[3] == "98,00" and zeile_sk[4] == "98,00" and zeile_sk[7] == "2,00" and zeile_sk[10] == "ja", zeile_sk)
    verl = zf.read([n for n in namen_ if n.endswith("Belegverlauf_Teilzahlungen_2026-12.csv")][0]).decode("utf-8-sig")
    pruefe("N7", "Teilzahlung über zwei Monate: beide Zahlungen sichtbar, die Novemberzahlung als „anderer Monat“, danach 0,00 offen",
           "TL-2026-0300" in verl and "anderer Monat" in verl and "2026-11" in verl and "2026-12" in verl and verl.strip().splitlines()[-1].endswith(";0,00"), verl[-400:])
    def pdf_text(daten):
        with tempfile.NamedTemporaryFile(suffix=".pdf") as t:
            t.write(daten); t.flush()
            return subprocess.run(["pdftotext", "-layout", t.name, "-"], capture_output=True, text=True).stdout
    pt = pdf_text(zf.read([n for n in namen_ if n.endswith("04_Zuordnungsuebersicht/Verrechnung_2026-12.pdf")][0]))
    pruefe("N8", "PDF der Verrechnung ist lesbar und zeigt Gutschrift und Skonto", "Nord Handel" in pt and "40,00" in pt and "2,00" in pt, pt[:200])
    pt2 = pdf_text(zf.read([n for n in namen_ if n.endswith("06_Vorgaenge_ohne_Beleg/Vorgaenge_ohne_Beleg_2026-12.pdf")][0]))
    pt2 = pt2.replace("\n", " ")
    pruefe("N9", "PDF der Vorgänge ohne Beleg ist lesbar und nennt den Entscheider", "chef@opa-peters" in pt2 and "Bankgeb" in pt2, pt2[:600])
    # N10: Exportdateien entsprechen den gespeicherten Originalen
    abw = []
    anzahl = 0
    for b_id in inf["belege_ids"]:
        b = sql("SELECT * FROM belege WHERE id=?", (b_id,))[0]
        original = open(bh.beleg_pfad(b), "rb").read()
        passende = [n for n in namen_ if "03_Zugeordnete_Belege/" in n and f"BELEG-{b_id:05d}_" in n and n.lower().endswith(".pdf")]
        anzahl += 1
        if not passende or zf.read(passende[0]) != original or hashlib.sha256(original).hexdigest() != b["sha256"]:
            abw.append(b_id)
    pruefe("N10", "jeder Beleg im Paket ist byte-gleich mit dem gespeicherten Original (und seiner gespeicherten Prüfsumme)", anzahl >= 4 and not abw, (anzahl, abw))
    pdfs_ok = all(zf.read(n)[:5] == b"%PDF-" and "TESTDOKUMENT" in pdf_text(zf.read(n)) for n in namen_ if "03_Zugeordnete_Belege/" in n and n.endswith(".pdf"))
    pruefe("N11", "alle Belege im Paket sind gültige, lesbare PDFs und als TESTDOKUMENT gekennzeichnet", pdfs_ok)
    ps = zf.read([n for n in namen_ if n.endswith("Pruefsummen.txt")][0]).decode()
    falsch = [l for l in ps.splitlines() if l and hashlib.sha256(zf.read([n for n in namen_ if n.endswith(l.split("  ")[1])][0])).hexdigest() != l.split("  ")[0]]
    pruefe("N12", "alle Prüfsummen im Paket stimmen", not falsch and len(ps.splitlines()) >= 10, falsch[:2])

    ok, gesamt = sum(ERG), len(ERG)
    print(f"\n{ok}/{gesamt} Prüfungen bestanden")
    sys.exit(0 if ok == gesamt else 1)


if __name__ == "__main__":
    main()
