#!/usr/bin/env python3
"""AP10-Test Teil 2: echte Web-Anfragen gegen eine eigene Testinstanz.

Rechte aller Rollen auf allen Adressen der Buchhaltung (Seiten, Downloads, Aktionen), Unternehmenssperre, Import über die Oberfläche,
Zuordnen/Bestätigen/Lösen/Ohne-Beleg, Steuerberaterpaket und Download, abgeschaltetes Leeren, gleichzeitige Bedienung, Bildschirmfotos.
Nur künstliche Daten, Testmodus (kein Postfachabruf, keine echten Mails).

Aufruf:  python3 werkzeuge/ap10test_web.py [--fotos <Ordner>] [--beispiel <Ordner>]
"""
import hashlib
import io
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
import threading
import urllib.parse
import urllib.request
import zipfile

os.environ.setdefault("LASTTEST_PORT", "8795")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402
import mailbasis as mab  # noqa: E402

DATEN = "/tmp/op-ap10-web"
DB = os.path.join(DATEN, "bestellsystem.db")
BHDB = os.path.join(DATEN, "buchhaltung", "buchhaltung.db")
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
ERG = []
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
BEISPIEL = sys.argv[sys.argv.index("--beispiel") + 1] if "--beispiel" in sys.argv else ""


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:300]}]" if detail and not ok else ""))


def sql(abfrage, *par, db=BHDB):
    con = sqlite3.connect(db, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(abfrage, par).fetchall()
    finally:
        con.close()


def sql_w(abfrage, *par, db=DB):
    con = sqlite3.connect(db, timeout=30)
    try:
        con.execute(abfrage, par)
        con.commit()
    finally:
        con.close()


def senden(cookie, pfad, daten, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    st, antwort, kopf = lt.ruf(pfad, urllib.parse.urlencode(d, doseq=True).encode(), cookie=cookie)
    return st, kopf.get("Location", ""), antwort


def hochladen(cookie, pfad, felder, dateien, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    felder = dict(felder)
    felder["op_merkmal"] = lt.merkmal(text)
    grenze = "----op-ap10-test"
    teile = [f'--{grenze}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in felder.items()]
    for name, daten in dateien:
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="datei"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + daten + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    req = urllib.request.Request(lt.BASIS + pfad, data=b"".join(teile))
    req.add_header("Content-Type", f"multipart/form-data; boundary={grenze}")
    req.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(req, timeout=60) as a:
            return a.status, a.headers.get("Location", ""), a.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as f:
        return f.code, f.headers.get("Location", ""), f.read().decode("utf-8", "replace")


def roh(cookie, pfad):
    anfrage = urllib.request.Request(lt.BASIS + pfad)
    anfrage.add_header("Cookie", cookie)
    try:
        with lt.OEFFNER.open(anfrage, timeout=60) as a:
            return a.status, a.read(), a.headers
    except urllib.error.HTTPError as f:
        return f.code, f.read(), f.headers


def anmelden(mail, rolle, uid=1):
    con = sqlite3.connect(DB, timeout=30)
    con.execute("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", (mail, rolle, sich.hashen(PASSWORT), "2026-12-12 08:00:00"))
    nid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    con.execute("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle) VALUES (?,?,?)", (nid, uid, rolle))
    con.commit()
    con.close()
    _, t, _ = lt.ruf("/admin/login")
    _, _, kopf = lt.ruf("/admin/login", {"email": mail, "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
    return lt.cookie_von(kopf, "admin")


def csv_bytes(zeilen):
    return ("Buchungstag;Valuta;Name Zahlungsbeteiligter;Verwendungszweck;Betrag;Waehrung;Kundenreferenz\n" + "\n".join(zeilen) + "\n").encode("utf-8")


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    pr = lt.starten(HIER, DATEN)
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)
    pfad = os.path.join(DATEN, "settings.json")
    einst = json.load(open(pfad, encoding="utf-8"))
    einst["locations"] = [{"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": True}]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": "", "COCKPIT_API_TOKEN": "apitoken-test"})
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
        chef = lt.cookie_von(kopf, "admin")
        rollen = ("verwaltung", "buchhaltung", "produktion", "service", "standortleitung")
        ck = {r: anmelden(f"{r}@example.invalid", r) for r in rollen}
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        melde("W0", "Anmeldung (alle Rollen und Standort)", chef and all(ck.values()) and sz)
        bh_ck = ck["buchhaltung"]

        # ---- künstliche Daten über die Oberfläche
        csv1 = csv_bytes([
            "02.11.2026;03.11.2026;Metro Cash und Carry;Rechnung RE-2026-1001 vom 28.10.2026;-119,00;EUR;REF1",
            "03.11.2026;03.11.2026;Milchhof Nord;Rg 4711 Milch;-250,00;EUR;REF2",
            "05.11.2026;05.11.2026;Stadtwerke;Strom Oktober;-88,40;EUR;",
            "06.11.2026;06.11.2026;Kunde Schmidt;Eistorte;180,00;EUR;",
            "07.11.2026;07.11.2026;Kontoführung;Gebühr;-4,90;EUR;",
        ])
        st, ort, _ = hochladen(bh_ck, "/admin/buchhaltung/konto/upload", {"konto_neu": "Sparkasse Geschäft"}, [("nov.csv", csv1)], "/admin/buchhaltung/auszuege")
        melde("W1", "Kontoauszug über die Oberfläche importiert", "msg=" in ort and len(sql("SELECT 1 FROM buchungen")) == 5, ort)
        st, ort, _ = hochladen(bh_ck, "/admin/buchhaltung/konto/upload", {"konto_neu": "Sparkasse Geschäft"}, [("nov.csv", csv1)], "/admin/buchhaltung/auszuege")
        melde("W2", "dieselbe Datei nochmal: nichts doppelt, verständliche Meldung", len(sql("SELECT 1 FROM buchungen")) == 5 and "schon importiert" in urllib.parse.unquote_plus(ort), ort)
        st, ort, _ = hochladen(bh_ck, "/admin/buchhaltung/konto/upload", {"konto_neu": "Sparkasse Geschäft"}, [("auszug.pdf", b"%PDF-1.4 x")], "/admin/buchhaltung/auszuege")
        melde("W3", "PDF-Kontoauszug: Hinweis auf CAMT/CSV", "CAMT" in urllib.parse.unquote_plus(ort) and "error=" in ort)

        # Belege direkt in die Buchhaltung (künstlich, mit Dateien in der gemeinsamen Ablage)
        import buchhaltung as bh
        import belegabgleich as bga
        mab.init(DB, os.path.join(DATEN, "ablage"), {"unternehmen": lambda: 1})
        bh.BASIS = os.path.join(DATEN, "buchhaltung")
        bh.ARCHIV = os.path.join(bh.BASIS, "archiv")
        bh.DB_PFAD = BHDB

        def beleg(lieferant, nr, datum, cent, art="ER"):
            import rechnungsdateien as _rd
            inhalt = _rd.test_beleg_pdf(lieferant, nr, datum, cent, art)
            doc_id, _n = mab.dokument_ablegen("buchhaltung", inhalt, f"{nr}.pdf", "application/pdf")
            con = sqlite3.connect(BHDB, timeout=30)
            c = con.execute("INSERT INTO belege (sha256, art, lieferant, rechnungsnr, datum, betrag, status, erstellt, doc_id, datei, original_name) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (hashlib.sha256(inhalt).hexdigest(), art, lieferant, nr, datum, cent, "geprueft", "2026-12-01", doc_id, f"doc:{doc_id}.pdf", f"{nr}.pdf"))
            con.commit()
            con.close()
            return c.lastrowid
        b_metro = beleg("Metro Cash und Carry", "RE-2026-1001", "2026-10-28", 11900)
        b_milch = beleg("Milchhof Nord", "4711", "2026-10-25", 25000)
        b_strom1 = beleg("Stadtwerke Nord", "SW-2026-0815", "2026-10-30", 8840)
        b_strom2 = beleg("Stadtwerke Süd", "SW-2026-0816", "2026-10-30", 8840)
        sql_w("UPDATE buchungen SET status='offen' WHERE 0", db=BHDB)
        bga.abgleichen()
        bu = {r["gegenpartei"]: r for r in sql("SELECT * FROM buchungen")}
        melde("W4", "eindeutige Treffer automatisch zugeordnet (Metro, Milchhof)", bu["Metro Cash und Carry"]["status"] == "zugeordnet" and bu["Milchhof Nord"]["status"] == "zugeordnet")
        melde("W5", "Stadtwerke: zwei gleich hohe Rechnungen → nur Vorschlag/Auswahl", bu["Stadtwerke"]["status"] in ("vorschlag", "offen") and bu["Stadtwerke"]["status"] != "zugeordnet")

        # ---- Rechte: Seiten
        seiten = ["/admin/buchhaltung", "/admin/buchhaltung/auszuege", "/admin/buchhaltung/bank", "/admin/buchhaltung/konten", f"/admin/buchhaltung/buchung?id={bu['Stadtwerke']['id']}",
                  "/admin/buchhaltung/vorschlaege", "/admin/buchhaltung/fehlend", f"/admin/buchhaltung/belegdetail?id={b_metro}", "/admin/buchhaltung/ablage", "/admin/buchhaltung/export?monat=2026-11",
                  "/admin/buchhaltung/belege", "/admin/buchhaltung/lieferanten", "/admin/buchhaltung/einstellungen", "/admin/buchhaltung/protokoll", f"/admin/buchhaltung/datei?id={b_metro}",
                  f"/admin/buchhaltung/beleg?id={b_metro}", "/admin/buchhaltung/status", "/admin/buchhaltung/export.zip?monat=2026-11", "/admin/buchhaltung/auszug?id=1", "/admin/buchhaltung/export/version?id=1"]
        for p in seiten:
            st, t, _ = lt.ruf(p, cookie=bh_ck)
            melde("R1", f"Rolle Buchhaltung darf: {p}", st in (200, 303, 404) and "Traceback" not in t and "fehlt die Berechtigung" not in t, st)
        verboten = []
        for rolle in ("verwaltung", "produktion", "service", "standortleitung"):
            for p in seiten:
                st, t, kopf = lt.ruf(p, cookie=ck[rolle])
                if st == 200 and "Für diesen Bereich fehlt die Berechtigung" not in t:
                    verboten.append((rolle, p, st))
        melde("R2", "Rollen ohne Buchhaltungsrecht kommen auf KEINE Buchhaltungsadresse (Seiten, Downloads)", not verboten, verboten[:4])
        statuscodes = {lt.ruf(p, cookie=ck["verwaltung"])[0] for p in seiten}
        melde("R3", "verwaltung: 403 (kein Recht) statt Inhalt", statuscodes == {403}, statuscodes)
        st, t, _ = lt.ruf("/admin/buchhaltung/bank", cookie=sz)
        melde("R4", "Standort-Anmeldung hat keinen Zugriff auf die Buchhaltung", st in (302, 303, 403) or "Bankbewegungen" not in t)
        st, t, _ = lt.ruf("/admin/buchhaltung/bank")
        melde("R5", "ohne Anmeldung kein Zugriff", "Bankbewegungen" not in t)
        sz_t = lt.ruf("/admin/buchhaltung/datei?id=%d" % b_metro, cookie=sz)
        melde("R6", "Standort kann Belegdatei nicht laden", sz_t[0] != 200 or b"k" not in sz_t[1][:0] and "TESTDOKUMENT" not in sz_t[1])
        st, daten, _ = roh(ck["verwaltung"], f"/admin/buchhaltung/datei?id={b_metro}")
        melde("R7", "verwaltung kann Belegdatei NICHT laden", "TESTDOKUMENT".encode() not in daten)
        st, daten, _ = roh(ck["buchhaltung"], f"/admin/buchhaltung/datei?id={b_metro}")
        melde("R8", "Buchhaltung kann Belegdatei laden (aus der gemeinsamen Ablage)", st == 200 and "TESTDOKUMENT".encode() in daten, st)

        # ---- Rechte: Aktionen ohne Recht ändern nichts
        vorher = (len(sql("SELECT 1 FROM buchungen")), len(sql("SELECT 1 FROM zuordnung")), len(sql("SELECT 1 FROM abgleich_log")))
        aktionen = [("/admin/buchhaltung/buchung/zuordnen", {"buchung_id": bu["Stadtwerke"]["id"], f"beleg_{b_strom1}": "1"}),
                    ("/admin/buchhaltung/buchung/kein-beleg", {"buchung_id": bu["Stadtwerke"]["id"], "grund": "böse"}),
                    ("/admin/buchhaltung/buchung/loesen", {"buchung_id": bu["Metro Cash und Carry"]["id"]}),
                    ("/admin/buchhaltung/leeren", {}), ("/admin/buchhaltung/monat/markieren", {"monat": "2026-11", "wert": "uebergeben"}),
                    ("/admin/buchhaltung/export/erstellen", {"monat": "2026-11"}), ("/admin/buchhaltung/ablage/uebernehmen", {})]
        for rolle in ("verwaltung", "produktion", "service", "standortleitung"):
            for pf, d in aktionen:
                st, ort, _ = senden(ck[rolle], pf, d, "/admin")
                melde("R9", f"{rolle}: POST {pf} wird abgewiesen", "error=" in ort or st in (302, 303, 403), (st, ort))
        nachher = (len(sql("SELECT 1 FROM buchungen")), len(sql("SELECT 1 FROM zuordnung")), len(sql("SELECT 1 FROM abgleich_log")))
        melde("R10", "abgewiesene Aktionen haben nichts verändert", vorher == nachher, (vorher, nachher))
        st, ort, _ = hochladen(ck["verwaltung"], "/admin/buchhaltung/konto/upload", {"konto_neu": "Fremd"}, [("x.csv", csv1)], "/admin")
        melde("R11", "verwaltung kann keinen Kontoauszug hochladen", len(sql("SELECT 1 FROM konten")) == 1 and (st in (302, 303, 403) or "error=" in ort), (ort, st, len(sql("SELECT 1 FROM konten"))))

        # ---- Unternehmenssperre
        sql_w("INSERT OR IGNORE INTO unternehmen (id, name, kurz, aktiv, erstellt) VALUES (2, 'Zweite Firma', 'zf', 1, '2026-12-01')")
        fremd = anmelden("fremd@example.invalid", "buchhaltung", uid=2)
        zeug = []
        for p in seiten[:12]:
            st, t, _ = lt.ruf(p, cookie=fremd)
            if st == 200 and "Für diesen Bereich fehlt die Berechtigung" not in t:
                zeug.append(p)
        melde("T1", "Benutzer mit Buchhaltungsrecht in einem ANDEREN Unternehmen sieht nichts", fremd and not zeug, zeug[:3])
        st, daten, _ = roh(fremd, f"/admin/buchhaltung/datei?id={b_metro}")
        melde("T2", "…und kann keine Belegdatei laden", "TESTDOKUMENT".encode() not in daten)
        st, ort, _ = senden(fremd, "/admin/buchhaltung/buchung/kein-beleg", {"buchung_id": bu["Stadtwerke"]["id"], "grund": "fremd"}, "/admin")
        melde("T3", "…und keine Aktion ausführen", sql("SELECT status FROM buchungen WHERE id=?", bu["Stadtwerke"]["id"])[0]["status"] != "kein_beleg")
        st, daten, _ = roh(fremd, "/admin/buchhaltung/export/version?id=1")
        melde("T4", "…und keinen Export laden", not daten.startswith(b"PK"))

        # ---- Ablauf: Auswahl, Bestätigen, Lösen, Ohne Beleg
        sid = bu["Stadtwerke"]["id"]
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/buchung/zuordnen", {"buchung_id": sid, f"beleg_{b_strom1}": "1"}, f"/admin/buchhaltung/buchung?id={sid}")
        melde("W6", "Beleg per Auswahl zugeordnet", sql("SELECT status FROM buchungen WHERE id=?", sid)[0]["status"] == "zugeordnet", ort)
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/buchung/zuordnen", {"buchung_id": sid, f"beleg_{b_metro}": "1"}, f"/admin/buchhaltung/buchung?id={sid}")
        melde("W7", "bereits vergebener Beleg wird nicht ein zweites Mal vergeben (Erklärung)", "error=" in ort and "schon zugeordnet" in urllib.parse.unquote_plus(ort), ort)
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/buchung/loesen", {"buchung_id": sid, "beleg_id": b_strom1, "grund": "Test"}, f"/admin/buchhaltung/buchung?id={sid}")
        melde("W8", "lösen mit Begründung, im Verlauf sichtbar", sql("SELECT status FROM buchungen WHERE id=?", sid)[0]["status"] != "zugeordnet" and "geloest" in lt.ruf(f"/admin/buchhaltung/buchung?id={sid}", cookie=bh_ck)[1])
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/buchung/kein-beleg", {"buchung_id": sid, "grund": ""}, f"/admin/buchhaltung/buchung?id={sid}")
        melde("W9", "ohne Grund kein „ohne Beleg“", "error=" in ort)
        gid = bu["Kontoführung"]["id"]
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/buchung/kein-beleg", {"buchung_id": gid, "grund": "Kontoführungsgebühr"}, f"/admin/buchhaltung/buchung?id={gid}")
        melde("W10", "Gebühr: ohne Beleg mit Grund", sql("SELECT klasse, ohne_beleg_grund FROM buchungen WHERE id=?", gid)[0]["klasse"] == "ohne_beleg")
        st, ort, _ = hochladen(bh_ck, "/admin/buchhaltung/buchung/beleg-hochladen", {"buchung_id": sid}, [("strom.pdf", __import__("rechnungsdateien").test_beleg_pdf("Stadtwerke Hochgeladen", "SW-UP-1", "2026-11-20", 8840))], f"/admin/buchhaltung/buchung?id={sid}")
        melde("W11", "Beleg zur Zahlung hochladen und zuordnen (Betrag unbekannt → aus Zahlung)", sql("SELECT status FROM buchungen WHERE id=?", sid)[0]["status"] == "zugeordnet", ort)
        st, ort, _txt = senden(bh_ck, "/admin/buchhaltung/buchung/notiz", {"buchung_id": bu["Kunde Schmidt"]["id"], "notiz": "Kunde zahlt bar nach"}, f"/admin/buchhaltung/buchung?id={bu['Kunde Schmidt']['id']}")
        melde("W12", "Notiz erscheint in der Liste Fehlende Belege", "Kunde zahlt bar nach" in lt.ruf("/admin/buchhaltung/fehlend?monat=2026-11", cookie=bh_ck)[1])
        st, t, _ = lt.ruf("/admin/buchhaltung/vorschlaege?monat=2026-11", cookie=bh_ck)
        melde("W13", "Vorschläge-Seite lädt", st == 200 and "Traceback" not in t)
        st, t, _ = lt.ruf("/admin/buchhaltung/bank?monat=2026-11&q=milch", cookie=bh_ck)
        melde("W14", "Schnellsuche in den Bankbewegungen", "Milchhof" in t and "Stadtwerke" not in t)
        st, t, _ = lt.ruf("/admin/buchhaltung/bank?monat=2026-11&zustand=offen", cookie=bh_ck)
        melde("W15", "Filter nach Stand", "Kunde Schmidt" in t and "Milchhof" not in t)

        # ---- Altes Leeren, Altadressen
        vor = len(sql("SELECT 1 FROM buchungen"))
        st, ort, _ = senden(ck["buchhaltung"], "/admin/buchhaltung/leeren", {}, "/admin/buchhaltung/einstellungen")
        melde("W16", "„Alles leeren“ ist abgeschaltet, nichts gelöscht", len(sql("SELECT 1 FROM buchungen")) == vor and "error=" in ort, ort)
        # ---- Export
        melde("W17", "Monat 2026-11 hat offene Zahlungen → Status „Belege fehlen“", "Belege fehlen" in lt.ruf("/admin/buchhaltung/export?monat=2026-11", cookie=bh_ck)[1])
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/monat/markieren", {"monat": "2026-11", "wert": "vollstaendig"}, "/admin/buchhaltung/export?monat=2026-11")
        melde("W18", "als vollständig markieren wird bei offenen Zahlungen verweigert", "error=" in ort and sql("SELECT markiert FROM monate WHERE monat='2026-11'") == [], ort)
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/export/erstellen", {"monat": "2026-11"}, "/admin/buchhaltung/export?monat=2026-11")
        t = lt.ruf("/admin/buchhaltung/export?monat=2026-11", cookie=bh_ck)[1]
        m = re.search(r'/admin/buchhaltung/export/version\?id=(\d+)', t)
        melde("W19", "Paket erstellt und als Version aufgelistet (mit Warnung)", "UNVOLLSTAENDIG" in urllib.parse.unquote_plus(ort) or "unvollständig" in urllib.parse.unquote_plus(ort).lower() and m, ort)
        st, daten, kopf = roh(bh_ck, f"/admin/buchhaltung/export/version?id={m.group(1)}") if m else (0, b"", {})
        z = zipfile.ZipFile(io.BytesIO(daten)) if daten[:2] == b"PK" else None
        namen = z.namelist() if z else []
        melde("W20", "ZIP lässt sich laden und enthält die fünf Ordner", z and all(any(f"/{o}/" in n for n in namen) for o in ("01_Kontoauszuege", "02_Bankbewegungen", "03_Zugeordnete_Belege", "04_Zuordnungsuebersicht", "05_Fehlende_Belege")), namen[:5])
        melde("W21", "Download ist Anhang (kein Inline)", "attachment" in str(kopf.get("Content-Disposition", "")) if kopf else False)
        st, daten2, kopf2 = roh(bh_ck, f"/admin/buchhaltung/auszug?id=1")
        melde("W22", "Bankoriginal lässt sich unverändert herunterladen", daten2 == csv1, st)
        # alle erledigen -> vollständig
        offene = [r for r in sql("SELECT id FROM buchungen WHERE status IN ('offen','vorschlag')")]
        for r in offene:
            senden(bh_ck, "/admin/buchhaltung/buchung/kein-beleg", {"buchung_id": r["id"], "grund": "Testgrund bewusst ohne Beleg"}, f"/admin/buchhaltung/buchung?id={r['id']}")
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/monat/markieren", {"monat": "2026-11", "wert": "vollstaendig"}, "/admin/buchhaltung/export?monat=2026-11")
        melde("W23", "alles erledigt: als vollständig markierbar", (sql("SELECT markiert FROM monate WHERE monat='2026-11'") or [{"markiert": ""}])[0]["markiert"] == "vollstaendig", ort)
        st, ort, _ = senden(bh_ck, "/admin/buchhaltung/monat/markieren", {"monat": "2026-11", "wert": "uebergeben"}, "/admin/buchhaltung/export?monat=2026-11")
        senden(bh_ck, "/admin/buchhaltung/export/erstellen", {"monat": "2026-11"}, "/admin/buchhaltung/export?monat=2026-11")
        staende = sql("SELECT * FROM export_staende WHERE monat='2026-11' ORDER BY id")
        melde("W24", "zwei Versionen mit Zeitstempel und Prüfsumme, die zweite vollständig", len(staende) == 2 and staende[1]["vollstaendig"] == 1 and staende[0]["vollstaendig"] == 0 and staende[1]["sha256"])
        senden(bh_ck, "/admin/buchhaltung/buchung/ohne-beleg-aufheben", {"buchung_id": gid}, f"/admin/buchhaltung/buchung?id={gid}")
        t = lt.ruf("/admin/buchhaltung/export?monat=2026-11", cookie=bh_ck)[1]
        melde("W25", "Änderung nach Übergabe: Status ändert sich sichtbar", "An Steuerberater übergeben" not in t.split("Erstellte Versionen")[0], t[t.find("Status"):t.find("Status") + 200])
        melde("W26", "Zugriffsprotokoll/Verlauf enthält die Handlungen", len(sql("SELECT 1 FROM abgleich_log WHERE benutzer LIKE 'buchhaltung@%'")) > 5)

        # ---- Gleichzeitig
        fehler = []

        def lauf(i):
            try:
                st, _o, _t = senden(bh_ck, "/admin/buchhaltung/buchung/notiz", {"buchung_id": bu["Kunde Schmidt"]["id"], "notiz": f"Notiz {i}"}, f"/admin/buchhaltung/buchung?id={bu['Kunde Schmidt']['id']}")
                if st not in (200, 302, 303):
                    fehler.append(st)
                lt.ruf("/admin/buchhaltung/bank?monat=2026-11", cookie=bh_ck)
            except Exception as f:
                fehler.append(repr(f))
        ts = [threading.Thread(target=lauf, args=(i,)) for i in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        melde("W27", "gleichzeitige Bedienung ohne Fehler", not fehler, fehler[:3])
        st, t, _ = lt.ruf("/admin/buchhaltung", cookie=bh_ck)
        melde("W28", "Übersicht zeigt den Hinweis „keine Buchführung“", "keine Buchführung" in t)

        if FOTOS or BEISPIEL:
            # zusätzliche künstliche Fälle für Bildschirmfotos und Beispielpaket (nur Anzeige, nicht Teil der Prüfungen)
            b_sk = beleg("Eisbecher Handel GmbH", "EH-2026-5501", "2026-11-04", 20000)
            b_t = beleg("Verpackung Nord KG", "VN-2026-0042", "2026-11-03", 100000)
            b_z1 = beleg("Zwilling Backwaren", "ZB-2026-11", "2026-11-02", 5500)
            b_z2 = beleg("Zwilling Backwaren", "ZB-2026-12", "2026-11-03", 5500)
            b_s1 = beleg("Milchhof Nord", "MN-2026-100", "2026-11-05", 10000)
            b_s2 = beleg("Milchhof Nord", "MN-2026-101", "2026-11-06", 20000)
            b_gs = beleg("Milchhof Nord", "GS-2026-7", "2026-11-09", 3000, art="GS")
            hochladen(bh_ck, "/admin/buchhaltung/konto/upload", {"konto": "Sparkasse Geschäft"}, [("nov-nachtrag.csv", csv_bytes([
                "12.11.2026;12.11.2026;Eisbecher Handel GmbH;EH-2026-5501 abzgl. 2% Skonto;-196,00;EUR;S1",
                "14.11.2026;14.11.2026;Verpackung Nord KG;Anzahlung VN-2026-0042;-400,00;EUR;T1",
                "20.11.2026;20.11.2026;Verpackung Nord KG;Restzahlung VN-2026-0042;-600,00;EUR;T2",
                "13.11.2026;13.11.2026;Zwilling Backwaren;Lieferung November;-55,00;EUR;Z1",
                "25.11.2026;25.11.2026;Milchhof Nord;Sammelzahlung MN-2026-100 MN-2026-101 abzgl. Gutschrift GS-2026-7;-270,00;EUR;M1",
                "28.11.2026;28.11.2026;Unbekannte Firma;Überweisung ohne Angabe;-23,80;EUR;U1"]))], "/admin/buchhaltung/auszuege")
            bga.setze_benutzer("buchhaltung@example.invalid")
            vorschlag_skonto = sql("SELECT id FROM buchungen WHERE referenz='S1'")[0]["id"]
            bga.bestaetigen(vorschlag_skonto, "buchhaltung@example.invalid", skonto=True) if sql("SELECT klasse FROM buchungen WHERE id=?", vorschlag_skonto)[0]["klasse"] == "wahrscheinlich" else None
            vorschlag_offen = sql("SELECT id FROM buchungen WHERE referenz='S1'")[0]["id"]
            bga.zuordnen(sql("SELECT id FROM buchungen WHERE referenz='T1'")[0]["id"], [b_t], art="hand", benutzer="buchhaltung@example.invalid") if sql("SELECT status FROM buchungen WHERE referenz='T1'")[0]["status"] != "zugeordnet" else None
            if FOTOS:
                os.makedirs(FOTOS, exist_ok=True)
                try:
                    from playwright.sync_api import sync_playwright
                    with sync_playwright() as pw:
                        br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
                        ctx = br.new_context(viewport={"width": 1280, "height": 900})
                        name, wert = bh_ck.split("=", 1)
                        ctx.add_cookies([{"name": name, "value": wert, "url": lt.BASIS}])
                        seite = ctx.new_page()
                        zid = sql("SELECT id FROM buchungen WHERE referenz='Z1'")[0]["id"]
                        for datei, pf in (("buchhaltung_uebersicht", "/admin/buchhaltung?monat=2026-11"), ("bankbewegungen", "/admin/buchhaltung/bank?monat=2026-11"),
                                          ("zuordnungsvorschlaege", "/admin/buchhaltung/vorschlaege?monat=2026-11"), ("fehlende_belege", "/admin/buchhaltung/fehlend?monat=2026-11"),
                                          ("belegdetails", f"/admin/buchhaltung/belegdetail?id={b_t}"), ("zahlungsdetail", f"/admin/buchhaltung/buchung?id={zid}"),
                                          ("monatsuebersicht", "/admin/buchhaltung?monat=2026-11"), ("steuerberaterexport", "/admin/buchhaltung/export?monat=2026-11"),
                                          ("kontoauszuege", "/admin/buchhaltung/auszuege"), ("belegablage", "/admin/buchhaltung/ablage")):
                            seite.goto(lt.BASIS + pf)
                            seite.screenshot(path=os.path.join(FOTOS, datei + ".png"), full_page=True)
                        handy = br.new_context(viewport={"width": 390, "height": 800})
                        handy.add_cookies([{"name": name, "value": wert, "url": lt.BASIS}])
                        s2 = handy.new_page()
                        s2.goto(lt.BASIS + "/admin/buchhaltung/fehlend?monat=2026-11")
                        s2.screenshot(path=os.path.join(FOTOS, "fehlende_belege_handy.png"), full_page=True)
                        br.close()
                except Exception as fehler_:
                    melde("W30", f"Bildschirmfotos: {fehler_}", False)
            if BEISPIEL:
                os.makedirs(BEISPIEL, exist_ok=True)
                for r in sql("SELECT id, klasse, vorschlag_ids FROM buchungen WHERE status IN ('offen','vorschlag') AND substr(datum,1,7)='2026-11'"):
                    ids = json.loads(r["vorschlag_ids"]) if r["vorschlag_ids"] else []
                    try:
                        if r["klasse"] == "mehrere" and ids:
                            bga.zuordnen(r["id"], [ids[0]], art="hand", benutzer="buchhaltung@example.invalid")
                        elif r["klasse"] == "wahrscheinlich":
                            bga.bestaetigen(r["id"], "buchhaltung@example.invalid")
                        else:
                            bga.ohne_beleg(r["id"], "Beispiel: bewusst ohne Beleg", benutzer="buchhaltung@example.invalid")
                    except bga.AbgleichFehler:
                        bga.ohne_beleg(r["id"], "Beispiel: bewusst ohne Beleg", benutzer="buchhaltung@example.invalid")
                senden(bh_ck, "/admin/buchhaltung/export/erstellen", {"monat": "2026-11"}, f"/admin/buchhaltung/buchung?id={gid}")
                letzte = sql("SELECT * FROM export_staende ORDER BY id DESC LIMIT 1")[0]
                _, d, _ = roh(bh_ck, f"/admin/buchhaltung/export/version?id={letzte['id']}")
                with open(os.path.join(BEISPIEL, "Beispiel_Steuerberaterpaket_2026-11.zip"), "wb") as f:
                    f.write(d)
    except BaseException:
        import traceback
        traceback.print_exc()
        ERG.append(False)
    finally:
        pr.send_signal(signal.SIGTERM)
        try:
            pr.wait(timeout=30)
        except Exception:
            pr.kill()
    ok, gesamt = sum(ERG), len(ERG)
    print(f"\n{ok}/{gesamt} Prüfungen bestanden")
    sys.exit(0 if ok == gesamt else 1)


if __name__ == "__main__":
    main()
