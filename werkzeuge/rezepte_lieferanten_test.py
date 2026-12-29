#!/usr/bin/env python3
"""Rezepte als ein Bereich und Lieferantenpreise (29.12.2026): Kosten beim Anlegen, vorgegebene Lieferanten, einfache Preisfrage.

Eigene Testinstanz mit künstlichen Daten, kein echtes Postfach, kein Mailversand.
Aufruf:  python3 werkzeuge/rezepte_lieferanten_test.py [--fotos <Ordner>]
"""
import json
import os
import re
import shutil
import signal
import sys
import urllib.parse
from email.message import EmailMessage

os.environ["LASTTEST_PORT"] = os.environ.get("LASTTEST_PORT_RL", "8811")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
import ap09test_web as T  # noqa: E402
import lasttest as lt  # noqa: E402
import datenbank as dbk  # noqa: E402
import kalkulation as kalk  # noqa: E402
import lieferantenpreise as lp  # noqa: E402
import mailbasis as mab  # noqa: E402
import rechnungen as rg  # noqa: E402
import rechnungsdateien as rd  # noqa: E402
import stammdaten as stam  # noqa: E402

DATEN = "/tmp/op-rezepte-lieferanten"
T.DATEN, T.DB = DATEN, os.path.join(DATEN, "bestellsystem.db")
melde, sql, senden, hochladen = T.melde, T.sql, T.senden, T.hochladen


def eins(abfrage, *par):
    z = sql(abfrage, *par)
    return z[0][0] if z else None


def text(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def meldung(ort):
    return urllib.parse.unquote_plus(ort)


def mail(von, betreff, anhang=None, name="Rechnung.pdf", nr="1"):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Date"], m["Message-ID"] = von, "rechnung@example.invalid", betreff, "Mon, 28 Dec 2026 09:00:00 +0100", f"<{nr}@probe.invalid>"
    m.set_content("Anbei die Rechnung.")
    if anhang:
        m.add_attachment(anhang, maintype="application", subtype="pdf", filename=name)
    return m.as_bytes()


class FalschesImap:
    """Nachbau von imaplib.IMAP4_SSL: hält fest, welche Nachrichten ganz heruntergeladen wurden."""
    mails, geladen, ordner = {}, [], []

    def __init__(self, *a, **k):
        pass

    def login(self, *a):
        return "OK", []

    def select(self, name, readonly=False):
        self.ordner.append(name)
        return "OK", []

    def search(self, *a):
        return "OK", [b" ".join(sorted(self.mails))]

    def fetch(self, nr, was):
        roh = self.mails[nr]
        if "HEADER.FIELDS" in was:
            kopf = b"".join(z + b"\r\n" for z in re.sub(rb"\r?\n[ \t]+", b" ", roh.split(b"\n\n")[0]).splitlines() if z.lower().startswith((b"message-id", b"from")))
            return "OK", [(b"1 (RFC822.SIZE %d BODY[HEADER] {%d}" % (len(roh), len(kopf)), kopf + b"\r\n"), b")"]
        self.geladen.append(nr)
        return "OK", [(b"1 (BODY[]", roh), b")"]

    def logout(self):
        pass


def pdf(lieferant, nummer, datum, zeilen, zusatz=""):
    return rd.rechnung_pdf(lieferant, nummer, datum, zeilen, zusatz=zusatz)


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    pr = lt.starten(HIER, DATEN, {"OP_MAIL_KONTEN_DATEI": ""})
    con = None
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PASSWORT, "passwort2": T.PASSWORT, "op_merkmal": lt.merkmal(t)})
        _, t, _ = lt.ruf("/admin/login")
        chef = lt.cookie_von(lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": T.PASSWORT, "op_merkmal": lt.merkmal(t)})[2], "admin")
        service = T.anmelden("service@example.invalid", "service")
        mab.init(T.DB, os.path.join(DATEN, "ablage"), {"unternehmen": lambda: 1})
        kalk.init(T.DB)
        kalk.einstellungen_anschluss(lambda: {"kalk_faktor": 4.0})
        con = dbk.verbinden(T.DB)

        def produkt(name, gebinde, uid=1):
            return con.execute("INSERT INTO products (name, package_size, category, source, visible_to, created_at, unternehmen_id, active) VALUES (?,?,'Zutat','Test','','2026-12-01T00:00:00',?,1)", (name, gebinde, uid)).lastrowid
        with dbk.transaktion(con):
            sahne, zucker, kakao, ohne = produkt("Sahne", "10 l Eimer"), produkt("Zucker", "25 kg Sack"), produkt("Kakao", "1 kg Dose"), produkt("Vanilleschote", "10 Stück")
            fremd = produkt("Fremdartikel geheim", "1 kg", 2)
            for uid, pid, num, preis, m, e in ((1, sahne, "SA-100", 40.0, 10, "l"), (1, zucker, "ZU-250", 30.0, 25, "kg"), (1, kakao, "KA-010", 12.0, 1, "kg"), (2, fremd, "SA-100", 77.0, 10, "l")):
                stam.bezugszeile_speichern(con, uid, pid, "Eisrohstoffe Nord GmbH", artikelnummer=num, preis=preis, inhalt_menge=m, inhalt_einheit=e, benutzer="Test", stand="2026-11-01", herkunft="manuell", neue_zeile=True)
            stam.lieferant_holen(con, 1, "Papierwelt Handel")
        nord = eins("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=1 AND name='Eisrohstoffe Nord GmbH'")

        print("R  Rezepte: ein Bereich, Kosten beim Anlegen")
        st, _, kopf = lt.ruf("/admin/kalkulation?msg=Hallo", cookie=chef)
        melde("R1", "alte Adresse „Kalkulation“ führt zu „Rezepte“, Meldung bleibt", st == 303 and kopf.get("Location") == "/admin/rezepte?msg=Hallo", (st, kopf.get("Location")))
        _, t, _ = lt.ruf("/admin/bereich?b=artikel", cookie=chef)
        melde("R2", "Menü: nur noch „Rezepte“, kein eigener Punkt „Kalkulation“", ">Rezepte" in t and "Kalkulation<" not in t and "/admin/kalkulation\"" not in t)
        _, t, _ = lt.ruf("/admin/kalkulation/rezept?id=neu", cookie=chef)
        melde("R3", "Neues Rezept: Zutaten und Kosten auf derselben Seite, fremde Artikel fehlen", "Kosten dieses Rezepts" in t and f'value="a:{sahne}"' in t and "Fremdartikel" not in t)
        felder = {"name": "Schoko-Eis", "einheit": "l", "portionen": "40", "verkaufspreis": "", "mwst": "", "faktor": "", "menge_hand": "",
                  "z_artikel": [f"a:{sahne}", f"a:{zucker}", f"a:{kakao}", ""], "z_menge": ["4", "1500", "0,5", ""], "z_einheit": ["l", "g", "kg", "kg"]}
        st, _, t = senden(chef, "/admin/kalkulation/rezept/kosten", felder, "/admin/kalkulation/rezept?id=neu")
        melde("R4", "Kosten vor dem Speichern: 16,00 + 1,80 + 6,00 = 23,80 €, je Portion 0,595 €, empfohlen 2,60 €", st == 200 and all(w in t for w in ("16,00 €", "1,80 €", "6,00 €", "23,80 €", "0,59 €", "2,60 €")), text(t)[:300])
        melde("R5", "das Rechnen speichert nichts", eins("SELECT COUNT(*) FROM rezepte") == 0)
        st, _, t = senden(chef, "/admin/kalkulation/rezept/kosten", {**felder, "z_artikel": [f"a:{fremd}", f"a:{ohne}"], "z_menge": ["1", "2"], "z_einheit": ["kg", "st"]}, "/admin/kalkulation/rezept?id=neu")
        melde("R6", "fremder Artikel verrät nichts, fehlender Preis wird benannt statt 0 €", "geheim" not in t and "77" not in t and "Preis fehlt" in t and "unvollständig" in t, text(t)[:300])
        st, _, t = senden(service, "/admin/kalkulation/rezept/kosten", felder, "/admin")
        melde("R7", "ohne Recht keine Kosten", st in (302, 303, 403) and "23,80" not in t, st)
        for nr, aend, soll in (("a", {"name": " "}, "Namen"), ("b", {"z_menge": ["4", "abc", "1", ""]}, "Zutat 2"), ("c", {"z_artikel": [f"a:{sahne}", f"a:{fremd}", "", ""], "z_menge": ["4", "1", "", ""]}, "Artikel"),
                               ("d", {"z_menge": ["4", "inf", "1", ""]}, "Zutat 2"), ("e", {"portionen": "viele"}, "Portionen"), ("f", {"z_artikel": ["", "", "", ""]}, "Zutat 1")):
            st, ort, t = senden(chef, "/admin/kalkulation/rezept/neu", {**felder, **aend}, "/admin/kalkulation/rezept?id=neu")
            melde("R8" + nr, f"Fehleingabe wird erklärt, nichts halb gespeichert, Eingaben bleiben ({soll})", st == 200 and soll in t and 'value="4"' in t and eins("SELECT COUNT(*) FROM rezepte") == 0 and eins("SELECT COUNT(*) FROM rezept_zutaten") == 0, (st, ort))
        st, ort, _ = senden(chef, "/admin/kalkulation/rezept/neu", {**felder, "verkaufspreis": "2,20"}, "/admin/kalkulation/rezept?id=neu")
        r1 = eins("SELECT id FROM rezepte WHERE name='Schoko-Eis'")
        melde("R9", "Speichern legt Rezept mit allen drei Zutaten an", r1 and f"id={r1}" in ort and eins("SELECT COUNT(*) FROM rezept_zutaten WHERE rezept_id=?", r1) == 3 and eins("SELECT verkaufspreis FROM rezepte WHERE id=?", r1) == 2.2, ort)
        _, t, _ = lt.ruf(f"/admin/kalkulation/rezept?id={r1}", cookie=chef)
        melde("R10", "gespeichertes Rezept zeigt dieselben Kosten unter den Zutaten", "Kosten dieses Rezepts" in t and "23,80 €" in t and t.index("<h3>Zutaten</h3>") < t.index("Kosten dieses Rezepts") < t.index("Preis und Ziel"))
        st, ort, _ = senden(chef, "/admin/kalkulation/rezept/neu", {"name": "Schokobecher", "einheit": "l", "portionen": "10", "z_artikel": [f"r:{r1}"], "z_menge": ["1"], "z_einheit": ["l"]}, "/admin/kalkulation/rezept?id=neu")
        r2 = eins("SELECT id FROM rezepte WHERE name='Schokobecher'")
        melde("R11", "eigenes Rezept als Zutat", r2 and eins("SELECT unterrezept_id FROM rezept_zutaten WHERE rezept_id=?", r2) == r1, meldung(ort))
        _, t, _ = lt.ruf("/admin/rezepte", cookie=chef)
        melde("R12", "eine Liste mit Zutaten, Kosten, Verkaufspreis, Empfehlung und Zielmarge", all(w in t for w in ("Schoko-Eis", "Sahne", "23,80 €", "2,20 €", "2,60 €", "unter Ziel", "Standard-Aufschlagsfaktor", "Rezeptblatt")) and "Sorte" not in text(t))

        print("\nL  Lieferantenpreise")
        _, t, _ = lt.ruf("/admin/rechnungen", cookie=chef)
        melde("L1", "zu Beginn steht kein Lieferant auf der Liste, nur anlegen reicht nicht", "Noch keiner." in t and lp.absender_filter(con, 1) is None)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "mail_abrufen"}, "/admin/rechnungen")
        melde("L2", "ohne Lieferant auf der Liste wird kein Postfach geöffnet", "noch kein Lieferant" in meldung(ort), meldung(ort))
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "lieferant_abruf", "lieferant": nord, "an": "1"}, "/admin/rechnungen")
        melde("L3", "auf die Liste kommt man nur über die erste Rechnung von Hand", "zuerst eine Rechnung von Hand" in meldung(ort) and eins("SELECT rechnung_abruf FROM stamm_lieferanten WHERE id=?", nord) is None, meldung(ort))
        d1 = pdf("Eisrohstoffe Nord GmbH", "RE-1", "10.12.2026", [("1", "SA-100", "Sahne 30 % Fett 10 l Eimer", "2", "Eim", "45,00", "", "90,00"), ("2", "ZU-250", "Zucker 25 kg Sack", "1", "Sa", "30,00", "", "30,00"),
                                                                 ("3", "PI-500", "Pistazienpaste 5 kg Eimer", "1", "Eim", "90,00", "", "90,00"), ("4", "", "Pfand Eimer", "2", "St", "5,00", "", "10,00")],
                 zusatz="Fragen: buchhaltung@eis-nord.example · Kunde: info@opapeters.de")
        st, ort, _ = hochladen(chef, "/admin/rechnungen/aktion", {"aktion": "hochladen"}, [("RE-1.pdf", d1)], "/admin/rechnungen")
        re1 = eins("SELECT id FROM rg_rechnungen WHERE rechnungsnummer='RE-1'")
        l = sql("SELECT rechnung_abruf, rechnung_absender FROM stamm_lieferanten WHERE id=?", nord)[0]
        melde("L4", "erste Rechnung von Hand: Lieferant steht auf der Liste, Absender aus der Rechnung, eigene Adresse nicht", l == (1, "eis-nord.example") and "auf der Liste" in meldung(ort), (l, meldung(ort)))
        melde("L5", "das andere Unternehmen ist unberührt", eins("SELECT rechnung_abruf FROM stamm_lieferanten WHERE unternehmen_id=2") is None)
        _, t, _ = lt.ruf("/admin/rechnungen", cookie=chef)
        melde("L6", "genau eine Frage: Sahne 40,00 → 45,00; gleicher Preis, Pfand und Unbekanntes fragen nicht", t.count("data-frage=") == 1 and all(w in t for w in ("Ein neuer Preis", "40,00 €", "45,00 €", "+12,5 %", "Ja, neuen Preis übernehmen", "Nein, alten Preis behalten")) and "Pistazien" not in text(t), text(t)[:400])
        melde("L7", "die Frage nennt die betroffenen Rezepte (auch über das Unterrezept)", "Schoko-Eis" in t and "Schokobecher" in t)
        f = lp.fragen(con, 1)[0]
        vorher = kalk.rechnen(con, 1, r1)["wareneinsatz"]
        st, ort, _ = senden(service, "/admin/rechnungen/aktion", {"aktion": "preis_ja", "position": f["id"], "preis": "45.0000"}, "/admin")
        melde("L8", "ohne Recht keine Antwort möglich", eins("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100' AND unternehmen_id=1") == 40.0, (st, ort))
        senden(chef, "/admin/rechnungen/aktion", {"aktion": "preis_ja", "position": f["id"], "preis": "44.0000"}, "/admin/rechnungen")
        melde("L9", "veralteter Preis im Formular: nichts übernommen", eins("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100' AND unternehmen_id=1") == 40.0)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "preis_ja", "position": f["id"], "preis": "45.0000"}, "/admin/rechnungen")
        nachher = kalk.rechnen(con, 1, r1)["wareneinsatz"]
        melde("L10", "Ja: Preis gilt sofort, Rezept ist neu gerechnet (23,80 → 25,80)", eins("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100' AND unternehmen_id=1") == 45.0 and abs(vorher - 23.8) < 1e-6 and abs(nachher - 25.8) < 1e-6
              and "Schoko-Eis" in meldung(ort), (vorher, nachher, meldung(ort)))
        melde("L11", "Preis des anderen Unternehmens unverändert, Verkaufspreis unverändert, Verlauf geschrieben", eins("SELECT einkaufspreis FROM produkt_haendler WHERE unternehmen_id=2") == 77.0 and eins("SELECT verkaufspreis FROM rezepte WHERE id=?", r1) == 2.2
              and eins("SELECT COUNT(*) FROM einkaufspreis_historie WHERE product_id=? AND neuer_preis=45.0 AND herkunft='rechnung'", sahne) == 1)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "preis_ja", "position": f["id"], "preis": "45.0000"}, "/admin/rechnungen")
        melde("L12", "doppeltes Ja: schon beantwortet", "schon beantwortet" in meldung(ort), meldung(ort))

        print("\nM  Mails nur von vorgegebenen Lieferanten")
        zeile = lambda preis, art="SA-100", bez="Sahne 30 % Fett 10 l Eimer": [("1", art, bez, "2", "Eim", preis, "", f"{float(preis.replace(',', '.')) * 2:.2f}".replace(".", ","))]
        FalschesImap.mails = {b"1": mail("Eis Nord Rechnung <re@eis-nord.example>", "RE-2", pdf("Eisrohstoffe Nord GmbH", "RE-2", "20.12.2026", zeile("48,00")), nr="n2"),
                              b"2": mail("Papierwelt Handel <rechnung@papierwelt.example>", "PW-9", pdf("Papierwelt Handel", "PW-9", "20.12.2026", zeile("9,00")), nr="p9"),
                              b"3": mail("Kundin <kundin@gmail.com>", "Eistorte", None, nr="k1"),
                              b"4": mail("Sub <x@mail.eis-nord.example>", "Newsletter", None, nr="n3"),
                              b"5": mail("Eis Nord <boese@eis-nord.example.boese.example>", "RE-3", pdf("Eisrohstoffe Nord GmbH", "RE-3", "21.12.2026", zeile("1,00")), nr="b1")}
        import imaplib
        imaplib.IMAP4_SSL = FalschesImap
        mab.PAUSE_JE_NACHRICHT = 0
        konten = os.path.join(DATEN, "konten.json")          # nur im Testprozess, das laufende Programm kennt kein Postfach
        json.dump({"rechnung": {"imap_host": "x", "benutzer": "rechnung@example.invalid", "passwort": "x"}}, open(konten, "w"))
        os.chmod(konten, 0o600)
        os.environ["OP_MAIL_KONTEN_DATEI"] = konten
        mab.rechnungs_filter_anschluss(lambda uid: lp.absender_filter(con, uid))
        with dbk.transaktion(con):
            con.execute("INSERT OR REPLACE INTO mail_zuordnung (unternehmen_id, zweck, konto) VALUES (1,'rechnungen_abruf','rechnung')")
        postfach = mab.ImapSmtpPostfach({"imap_host": "x", "benutzer": "x", "passwort": "x"})
        import verwaltung_ap09 as vap
        vap.H["db"] = lambda: dbk.verbinden(T.DB)
        lauf = lambda: mab.automatik_lauf(lambda zweck: (postfach, "rechnung", ""), None, True, vap.rechnungen_aus_mails)
        meld = lauf()
        melde("M1", "nur Mails des vorgegebenen Lieferanten werden heruntergeladen, Kundenmail und fremder Händler bleiben unangetastet", sorted(FalschesImap.geladen) == [b"1", b"4"] and len(FalschesImap.ordner) == 1, (FalschesImap.geladen, FalschesImap.ordner, meld))
        melde("M2", "nachgemachte Adresse (eis-nord.example.boese.example) zählt nicht", b"5" not in FalschesImap.geladen and not eins("SELECT 1 FROM rg_rechnungen WHERE rechnungsnummer='RE-3'"))
        fr = lp.fragen(con, 1)
        melde("M3", "neue Rechnung per Mail stellt eine Frage: 45,00 → 48,00", len(fr) == 1 and fr[0]["neuer_preis"] == 48.0 and fr[0]["quelle"] == "mail", [dict(x) for x in fr])
        import benachrichtigungen as bn
        m_ = bn._q_rechnungen(con, 1)
        melde("M4", "eine Benachrichtigung für die Preisfrage, ohne Beträge", len(m_) == 1 and m_[0]["link"] == "/admin/rechnungen" and "48" not in json.dumps(m_), m_)
        FalschesImap.geladen.clear()
        lauf()
        melde("M5", "zweiter Lauf lädt nichts erneut", FalschesImap.geladen == [] and eins("SELECT COUNT(*) FROM rg_rechnungen WHERE rechnungsnummer='RE-2'") == 1, FalschesImap.geladen)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "preis_nein", "position": fr[0]["id"]}, "/admin/rechnungen")
        melde("M6", "Nein: alter Preis bleibt, keine Frage mehr", eins("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100' AND unternehmen_id=1") == 45.0 and not lp.fragen(con, 1) and "bleibt beim bisherigen Preis" in meldung(ort), meldung(ort))
        def neu(nummer, datum, preis):
            with dbk.transaktion(con):
                return rg.erfassen(con, 1, pdf("Eisrohstoffe Nord GmbH", nummer, datum, zeile(preis)), nummer + ".pdf", "Test", quelle="mail")[0]
        neu("RE-4", "22.12.2026", "48,00")
        melde("M7", "derselbe abgelehnte Preis wird nicht noch einmal gefragt", not lp.fragen(con, 1))
        neu("RE-5", "05.12.2026", "44,00")
        melde("M8", "eine ältere Rechnung fragt nicht", not lp.fragen(con, 1))
        neu("RE-6", "23.12.2026", "49,00"); neu("RE-7", "24.12.2026", "50,00")
        fr = lp.fragen(con, 1)
        melde("M9", "mehrere Rechnungen: nur die neueste fragt", len(fr) == 1 and fr[0]["neuer_preis"] == 50.0, [x["neuer_preis"] for x in fr])
        senden(chef, "/admin/rechnungen/aktion", {"aktion": "lieferant_abruf", "lieferant": nord, "an": "0"}, "/admin/rechnungen")
        melde("M10", "Lieferant abgeschaltet: keine Suche, keine Fragen aus seinen Mails, Daten bleiben", lp.absender_filter(con, 1) is None and not lp.fragen(con, 1) and eins("SELECT COUNT(*) FROM rg_rechnungen") >= 5)
        FalschesImap.ordner.clear()
        lauf()
        melde("M11", "steht niemand auf der Liste, wird das Postfach gar nicht geöffnet", FalschesImap.ordner == [])
        hochladen(chef, "/admin/rechnungen/aktion", {"aktion": "hochladen"}, [("RE-8.pdf", pdf("Eisrohstoffe Nord GmbH", "RE-8", "25.12.2026", zeile("120,00")))], "/admin/rechnungen")
        melde("M12", "bewusst abgeschaltet bleibt abgeschaltet, die Rechnung von Hand fragt trotzdem", eins("SELECT rechnung_abruf FROM stamm_lieferanten WHERE id=?", nord) == 0 and [x["neuer_preis"] for x in lp.fragen(con, 1)] == [120.0])
        f = lp.fragen(con, 1)[0]
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "preis_ja", "position": f["id"], "preis": "120.0000"}, "/admin/rechnungen")
        melde("M13", "mehr als verdoppelt: ohne zusätzlichen Haken nicht", "Haken" in meldung(ort) and eins("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100' AND unternehmen_id=1") == 45.0, meldung(ort))
        senden(chef, "/admin/rechnungen/aktion", {"aktion": "preis_ja", "position": f["id"], "preis": "120.0000", "bestaetigt": "1"}, "/admin/rechnungen")
        melde("M14", "mit Haken wird übernommen", eins("SELECT einkaufspreis FROM produkt_haendler WHERE artikelnummer='SA-100' AND unternehmen_id=1") == 120.0)
        for nr, wert, soll in (("a", "Rechnung@Neu-Nord.example, www.nord.example", "Absender gespeichert"), ("b", "gmail.com", "vollständige Mailadresse"), ("c", "<script>", "keine Mailadresse")):
            st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "lieferant_absender", "lieferant": nord, "absender": wert}, "/admin/rechnungen")
            melde("M15" + nr, f"Absender pflegen: {wert}", soll in meldung(ort), meldung(ort))
        melde("M16", "Absender bereinigt gespeichert", eins("SELECT rechnung_absender FROM stamm_lieferanten WHERE id=?", nord) == "rechnung@neu-nord.example, nord.example")
        fremd_l = eins("SELECT id FROM stamm_lieferanten WHERE unternehmen_id=2")
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "lieferant_absender", "lieferant": fremd_l, "absender": "x.example"}, "/admin/rechnungen")
        melde("M17", "Lieferant eines anderen Unternehmens nicht änderbar", eins("SELECT rechnung_absender FROM stamm_lieferanten WHERE id=?", fremd_l) == "" and "error=" in ort)

        print("\nN  Neuer Händler, neuer Artikel")
        d2 = pdf("Bechermann KG", "B-77", "26.12.2026", [("1", "BE-1", "Pappbecher weiss 1000 Stück", "1", "Kt", "38,00", "", "38,00"), ("2", "BE-2", "Vanilleschote Bund 10 Stück", "1", "Kt", "15,00", "", "15,00")], zusatz="www.bechermann.example")
        st, ort, _ = hochladen(chef, "/admin/rechnungen/aktion", {"aktion": "hochladen"}, [("B-77.pdf", d2)], "/admin/rechnungen")
        rb = eins("SELECT id FROM rg_rechnungen WHERE rechnungsnummer='B-77'")
        seite = f"/admin/rechnungen/ansicht?id={rb}"
        _, t, _ = lt.ruf(seite, cookie=chef)
        melde("N1", "unbekannter Händler: Name lässt sich direkt auf der Rechnung eintragen", seite in ort and 'name="lieferant_neu"' in t and "zuerst oben den Lieferanten" in t)
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "lieferant", "rechnung": rb, "lieferant": "", "lieferant_neu": "Bechermann KG"}, seite)
        l = sql("SELECT id, rechnung_abruf, rechnung_absender FROM stamm_lieferanten WHERE name='Bechermann KG' AND unternehmen_id=1")
        melde("N2", "neuer Händler angelegt und ab jetzt auf der Liste", l and l[0][1:] == (1, "bechermann.example"), (l, meldung(ort)))
        pos = {a: i for i, a in sql("SELECT id, artikelnr FROM rg_positionen WHERE rechnung_id=?", rb)}
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "neuer_artikel", "rechnung": rb, "position": pos["BE-1"], "name": "Pappbecher weiß", "packung_menge": "1000", "packung_einheit": "Stück", "kategorie": "Verbrauchsmaterial", "bestellbar": "1"}, seite)
        a = sql("SELECT id, einkaufspreis, category, visible_to, active FROM products WHERE name='Pappbecher weiß'")
        melde("N3", "neuer Artikel in einem Schritt mit Preis, Warengruppe und für Standorte bestellbar", a and a[0][1] == 38.0 and a[0][2] == "Verbrauchsmaterial" and a[0][3] == "all_locations" and a[0][4] == 1, (a, meldung(ort)))
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "zuordnen", "rechnung": rb, "position": pos["BE-2"], "ziel": f"neu:{ohne}", "packung_menge": "10", "packung_einheit": "Stück"}, seite)
        melde("N4", "vorhandenem Artikel ohne Preis zugeordnet, Preis übernommen", eins("SELECT einkaufspreis FROM products WHERE id=?", ohne) == 15.0 and eins("SELECT status FROM rg_positionen WHERE id=?", pos["BE-2"]) == "uebernommen", meldung(ort))
        p3 = eins("SELECT id FROM rg_positionen WHERE rechnung_id=? AND artikelnr='PI-500'", re1)
        anzahl = eins("SELECT COUNT(*) FROM products")
        st, ort, _ = senden(chef, "/admin/rechnungen/aktion", {"aktion": "neuer_artikel", "rechnung": re1, "position": p3, "name": "", "packung_menge": "5", "packung_einheit": "kg"}, f"/admin/rechnungen/ansicht?id={re1}")
        melde("N5", "ohne Namen wird nichts halb angelegt", eins("SELECT COUNT(*) FROM products") == anzahl and "error=" in ort, meldung(ort))
        senden(chef, "/admin/rechnungen/aktion", {"aktion": "neuer_artikel", "rechnung": re1, "position": p3, "name": "Pistazienpaste"}, f"/admin/rechnungen/ansicht?id={re1}")
        a = sql("SELECT einkaufspreis, visible_to FROM products WHERE name='Pistazienpaste'")
        melde("N6", "ohne Haken bleibt der neue Artikel für Standorte unsichtbar", a == [(90.0, "")], a)
        pi = eins("SELECT id FROM products WHERE name='Pistazienpaste'")
        with dbk.transaktion(con):
            rg.erfassen(con, 1, pdf("Bechermann KG", "B-78", "27.12.2026", zeile("41,00", "BE-1", "Pappbecher weiss 1000 Stück")), "B-78.pdf", "Test", quelle="mail")
        # 2 Kartons zu 41,00
        fr = [x for x in lp.fragen(con, 1) if x["artikel"] == "Pappbecher weiß"]
        melde("N7", "nächste Rechnung des neuen Händlers erkennt den Artikel von selbst: 38,00 → 41,00", len(fr) == 1 and fr[0]["neuer_preis"] == 41.0, fr)
        _, t, _ = lt.ruf("/admin/kalkulation/rezept?id=neu", cookie=chef)
        melde("N8", "neuer Artikel steht sofort für Rezepte bereit", f'value="a:{pi}"' in t)

        print("\nU  Umstellung vorhandener Daten")
        with dbk.transaktion(con):
            con.execute("ALTER TABLE stamm_lieferanten DROP COLUMN rechnung_abruf")
            con.execute("UPDATE rg_rechnungen SET quelle='mail' WHERE lieferant_id=?", (l[0][0],))
            con.execute("UPDATE rg_positionen SET status='offen' WHERE rechnung_id IN (SELECT id FROM rg_rechnungen WHERE lieferant_id=?)", (l[0][0],))
        lp.init(T.DB)
        lp.init(T.DB)
        st_ = dict(sql("SELECT name, rechnung_abruf FROM stamm_lieferanten WHERE unternehmen_id=1"))
        melde("U1", "nur Lieferanten mit Rechnung von Hand oder übernommenem Preis kommen beim ersten Start auf die Liste", st_["Eisrohstoffe Nord GmbH"] == 1 and st_["Bechermann KG"] is None and st_["Papierwelt Handel"] is None, st_)
        with dbk.transaktion(con):
            con.execute("UPDATE stamm_lieferanten SET rechnung_abruf=0 WHERE id=?", (nord,))
        lp.init(T.DB)
        melde("U2", "ein späterer Start ändert die Auswahl nicht", eins("SELECT rechnung_abruf FROM stamm_lieferanten WHERE id=?", nord) == 0)
        with dbk.transaktion(con):
            con.execute("UPDATE stamm_lieferanten SET rechnung_abruf=1 WHERE unternehmen_id=1 AND name<>'Papierwelt Handel'")
            con.execute("UPDATE rg_rechnungen SET quelle='upload' WHERE lieferant_id=?", (l[0][0],))
        browser(chef, r1, rb, sahne)
    except BaseException:
        import traceback
        traceback.print_exc()
        T.ERG.append(False)
    finally:
        if con:
            con.close()
        pr.send_signal(signal.SIGTERM)
        try:
            pr.wait(timeout=30)
        except Exception:
            pr.kill()
    ok = sum(T.ERG)
    print(f"\n{ok} von {len(T.ERG)} Prüfungen bestanden.")
    sys.exit(0 if ok == len(T.ERG) else 1)


def browser(chef, r1, rb, sahne):
    print("\nB  Im Browser (Computer und Handy)")
    from playwright.sync_api import sync_playwright
    if FOTOS:
        os.makedirs(FOTOS, exist_ok=True)
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        name, wert = chef.split("=", 1)
        for geraet, breite, hoehe in (("computer", 1280, 900), ("handy", 390, 844)):
            ctx = br.new_context(viewport={"width": breite, "height": hoehe}, service_workers="block")
            ctx.add_cookies([{"name": name, "value": wert, "url": lt.BASIS}])
            s = ctx.new_page()
            fehler = []
            s.on("pageerror", lambda e: fehler.append(str(e)))

            def foto(datei, voll=True):
                if FOTOS:
                    s.screenshot(path=os.path.join(FOTOS, f"{datei}_{geraet}.png"), full_page=voll)

            s.goto(lt.BASIS + "/admin/kalkulation/rezept?id=neu", wait_until="load")
            s.locator("#rezeptNeu input[name=name]").fill(f"Vanilleeis {geraet}")
            s.locator("#rezeptNeu input[name=portionen]").fill("50")
            for i, (artikel, menge, einheit) in enumerate((("Sahne", "3", "l"), ("Zucker", "1,2", "kg"), ("Vanilleschote", "4", "st"), ("Pistazienpaste", "200", "g"))):
                if i >= s.locator("#rezeptZutaten .rz-zutat").count():
                    s.locator("#rezeptMehr").click()
                z = s.locator("#rezeptZutaten .rz-zutat").nth(i)
                feld = z.locator(".op-auswahl-eingabe").first
                feld.wait_for()
                feld.fill(artikel)
                z.locator(".op-auswahl-eintrag").first.click()
                z.locator("input[name=z_menge]").fill(menge)
                z.locator("select[name=z_einheit]").evaluate("(e, w) => { e.value = w; e.dispatchEvent(new Event('change', {bubbles: true})); }", einheit)
            # 3 l Sahne 36,00 + 1,2 kg Zucker 1,44 + 4 Schoten 6,00 + 0,2 kg Pistazie 3,60 = 47,04
            try:
                s.wait_for_function("document.getElementById('rezeptKosten').textContent.includes('47,04')", timeout=6000)
                da = True
            except Exception:
                da = False
            melde("B1" + geraet[0], f"{geraet}: Kosten erscheinen beim Eintippen von selbst (47,04 €), auch in nachgelegter Zeile", da, s.locator("#rezeptKosten").inner_text()[:300])
            ueber = s.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            melde("B2" + geraet[0], f"{geraet}: Seite passt in die Breite", ueber <= 0, ueber)
            foto("neues-rezept")
            s.locator("#rezeptZutaten .rz-weg").nth(3).click()
            s.wait_for_function("document.getElementById('rezeptKosten').textContent.includes('43,44')", timeout=6000)
            s.locator("#rezeptNeu button[type=submit]").click()
            s.wait_for_url("**/admin/kalkulation/rezept?id=*")
            melde("B3" + geraet[0], f"{geraet}: gespeichert, gleiche Kosten im Rezept", "43,44 €" in s.locator("main").inner_text() and "id=neu" not in s.url, s.url)
            foto("rezept")
            for datei, pf in (("rezepte", "/admin/rezepte"), ("lieferantenpreise", "/admin/rechnungen"), ("rechnung", f"/admin/rechnungen/ansicht?id={rb}"), ("lieferanten", "/admin/lieferanten"), ("rechnungen-alle", "/admin/rechnungen?ansicht=alle")):
                s.goto(lt.BASIS + pf, wait_until="load")
                ueber = s.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                melde("B4" + geraet[0], f"{geraet}: {pf} passt in die Breite", ueber <= 0, ueber)
                foto(datei)
            if geraet == "handy":
                s.goto(lt.BASIS + "/admin/rechnungen", wait_until="load")
                vor = s.locator("[data-frage]").count()
                s.locator("[data-frage] button.primary").first.click()
                s.wait_for_load_state("load")
                melde("B5", "Handy: ein Tipp auf Ja genügt", vor >= 1 and s.locator("[data-frage]").count() == vor - 1 and "übernommen" in s.locator("main").inner_text(), vor)
            melde("B6" + geraet[0], f"{geraet}: keine Skriptfehler", not fehler, fehler)
            ctx.close()
        br.close()


if __name__ == "__main__":
    main()
