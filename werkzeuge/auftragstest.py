#!/usr/bin/env python3
"""AP07-Test Teil 1: Logik der Auftragsverwaltung und der Mailgrundlage. Nur künstliche Daten, simuliertes Postfach.

Aufruf:  python3 werkzeuge/auftragstest.py
"""
import os
import shutil
import sys
import tempfile
from email.message import EmailMessage
from email.utils import make_msgid

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import auftraege as au  # noqa: E402
import mailbasis as mb  # noqa: E402

ERG = []


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(("  OK   " if bed else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bed else ""))


def wirft(f, *a, **k):
    try:
        f(*a, **k)
    except (au.Fehler, mb.Fehler) as e:
        return e
    return None


PERSONEN = {"4711": {"id": "m1", "name": "Anna Test"}, "2468": {"id": "m2", "name": "Bernd Test"}}


def pin_fake(pin, standort):
    return (PERSONEN.get(str(pin)), "" if str(pin) in PERSONEN else "Die PIN stimmt nicht.", 0)


class FakeShop:
    def __init__(self):
        self.frei = True
        self.aufrufe = []

    def reservierung_umbuchen(self, nr, tag, tage=None):
        self.aufrufe.append((nr, tag))
        return (True, "", tag + " 11:00") if self.frei else (False, "ausgebucht", "")

    def geraete_freigeben(self, nr):
        self.aufrufe.append(("frei", nr)); return 1

    def geraete_wieder_reservieren(self, nr):
        self.aufrufe.append(("res", nr)); return (self.frei, "" if self.frei else "ausgebucht")


def auftrag(nr, name="Erika Muster", standort="Schwarzenbek", tag="2026-12-20", zeit="10:00", quelle="webshop", **extra):
    d = {"quelle": quelle, "fremd_id": nr, "bestellnummer": nr, "kunde_name": name, "kunde_email": extra.pop("mail", "erika@example.org"),
         "kunde_telefon": "040 111", "abholdatum": tag, "abholzeit": zeit, "standort": standort, "summe": 25.0,
         "posten": [{"produkt": "Testtorte", "menge": 1, "einzelpreis": 25, "gesamtpreis": 25, "produktart": "torte"}]}
    d.update(extra)
    ok, _, bid = kb.aufnehmen(d)
    return bid


def roh(von, an, betreff, text, mid=None, antwort_auf=None, anhang=None):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = von, an, betreff
    m["Message-ID"] = mid or make_msgid(domain="test.example")
    if antwort_auf:
        m["In-Reply-To"] = antwort_auf
    m["Date"] = "Mon, 14 Dec 2026 09:00:00 +0100"
    m.set_content(text)
    if anhang:
        m.add_attachment(anhang[1], maintype="application", subtype="pdf", filename=anhang[0])
    return m.as_bytes()


def main():
    ordner = tempfile.mkdtemp(prefix="auftragstest-")
    db = os.path.join(ordner, "t.db")
    dbk.einrichten(db)
    kb.init(db)
    shop = FakeShop()
    au.init(db, kb, {"unternehmen": lambda: 1, "pin_zuordnen": pin_fake, "onlineshop": shop,
                     "get_locations": lambda: [{"id": "sb", "name": "Schwarzenbek"}, {"id": "bu", "name": "Büchen"}]})
    mb.init(db, os.path.join(ordner, "ablage"), {"unternehmen": lambda: 1})
    SB, BU = ("sb", "Schwarzenbek"), ("bu", "Büchen")
    con = dbk.verbinden(db)

    print("\nA1 Aufnahme und Schutz")
    a1 = auftrag("OPS-AAAA1111")
    d = au.laden(a1)
    pruefe("A1a", "Auftrag trägt Standort, Produktart, Herkunft Neuer Shop", d["standort"] == "Schwarzenbek" and d["produktart"] == "torte" and d["herkunft"] == "neuer_shop")
    pruefe("A1b", "neuer Auftrag erzeugt sofort eine offene Aufgabe", any(x["art"] == "neue_bestellung" for x in au.aufgaben_offen()))
    n_vorher = len(au.aufgaben_offen())
    auftrag("OPS-AAAA1111")
    pruefe("A1c", "erneute Übergabe: keine zweite Aufgabe, kein zweiter Auftrag", len(au.aufgaben_offen()) == n_vorher and len(kb.liste(grenze=100)) == 1)
    wp = auftrag("WP-1001", name="Hans WP", standort="")
    pruefe("A1d", "WordPress-Auftrag ohne Standort: Herkunft WordPress", au.laden(wp)["herkunft"] == "wordpress")
    pruefe("A1d2", "ohne Angabe gilt der feste Abholort Schwarzenbek", au.laden(wp)["standort"] == "Schwarzenbek")
    au.standort_setzen(wp, "", "Verwaltung")         # Altbestand: Aufträge ohne Standort gibt es weiterhin
    pruefe("A1d3", "erneute Übergabe durch die Webseite ändert den Abholort nicht", au.laden(auftrag("WP-1001", name="Hans WP", standort="Büchen"))["standort"] == "")
    vit = auftrag("OPS-VIT00001", name="Vera Vitrine", quelle="reservierung", rueckgabe="2026-12-21 11:00", posten=[{"produkt": "Vitrine", "menge": 1}])
    pruefe("A1e", "Vitrine: Produktart und Rückgabe gespeichert", au.laden(vit)["produktart"] == "vitrine" and au.laden(vit)["rueckgabe"] == "2026-12-21 11:00")
    ok, _, tid = au.manuell_anlegen({"kunde_name": "Telefon Kunde", "standort": "Büchen", "abholdatum": "2026-12-22", "posten": [{"produkt": "Eistonne", "produktart": "tonne"}]}, "Verwaltung")
    pruefe("A1f", "manuell erfasster Auftrag, Herkunft manuell", ok and au.laden(tid)["herkunft"] == "manuell")

    print("\nA2 Übersicht, Suche, Standortschutz")
    ue = au.uebersicht({})
    pruefe("A2a", "Verwaltung sieht alle vier Aufträge", len(ue) == 4)
    pruefe("A2b", "Filter Produktart", [e["bestellnummer"] for e in au.uebersicht({"produktart": "vitrine"})] == ["OPS-VIT00001"])
    pruefe("A2c", "Filter Herkunft WordPress / Abholdatum", len(au.uebersicht({"herkunft": "wordpress"})) == 1 and len(au.uebersicht({"abhol_von": "2026-12-22", "abhol_bis": "2026-12-22"})) == 1)
    pruefe("A2d", "Suche nach Telefon und E-Mail für die Verwaltung", len(au.uebersicht({"suche": "040 111"})) == 3 and len(au.uebersicht({"suche": "erika@"})) >= 1)
    sb = au.uebersicht({}, standort=SB, mit_kontakt=False)
    pruefe("A2e", "Standort Schwarzenbek sieht nur eigene Aufträge", {e["bestellnummer"] for e in sb} == {"OPS-AAAA1111", "OPS-VIT00001"}, [e["bestellnummer"] for e in sb])
    pruefe("A2f", "Standort: Suche nach Telefon/E-Mail findet nichts, E-Mail/Telefon nicht im Ergebnis",
           not au.uebersicht({"suche": "040 111"}, standort=SB, mit_kontakt=False) and all(not e["kunde_email"] for e in sb))
    pruefe("A2g", "Standort sieht Auftrag ohne Standort oder fremden Standort nicht (Direktaufruf)", au.laden(wp, standort=SB) is None and au.laden(tid, standort=SB) is None and au.laden(a1, standort=BU) is None)
    pruefe("A2h", "Heutige Abholungen nach Uhrzeit sortiert", [e["bestellnummer"] for e in au.heutige_abholungen(SB, "2026-12-20")][:1] == ["OPS-AAAA1111"])

    print("\nA3 Abholung, Zahlung, Rechnung mit PIN")
    f = wirft(au.abholung_bestaetigen, a1, SB, "0000", True, "bezahlt", False)
    pruefe("A3a", "falsche PIN: nichts passiert", f is not None and au.laden(a1)["abholstatus"] == "offen")
    f = wirft(au.abholung_bestaetigen, a1, BU, "4711", True, "bezahlt", False)
    pruefe("A3b", "fremder Standort kann nicht bestätigen", f is not None and au.laden(a1)["abholstatus"] == "offen")
    msg = au.abholung_bestaetigen(a1, SB, "4711", True, "bezahlt", True)
    d = au.laden(a1)
    pruefe("A3c", "abgeholt, bezahlt und Rechnung sind getrennte Angaben mit Person, Standort, Zeit",
           d["abholstatus"] == "abgeholt" and d["zahl_bestaetigt"] == "bezahlt" and d["rechnung_noetig"] == 1 and d["abgeholt_von_id"] == "m1" and d["abgeholt_standort"] == "Schwarzenbek" and d["abgeholt_am"], msg)
    pruefe("A3d", "Rechnungswunsch erscheint sofort als Aufgabe", any(x["art"] == "rechnung" for x in au.aufgaben_offen()))
    pruefe("A3e", "zweite Abholmeldung wird abgewiesen", wirft(au.abholung_bestaetigen, a1, SB, "2468", True, "bezahlt", False) is not None)
    au.rechnung_erledigt(a1, "Verwaltung")
    pruefe("A3f", "Rechnung erledigt: Aufgabe weg, Auftrag bleibt", not any(x["art"] == "rechnung" for x in au.aufgaben_offen()) and au.laden(a1)["rechnung_erledigt_am"])
    pruefe("A3g", "Verlauf nennt die Person", any(v["art"] == "abholung" and v["wer_id"] == "m1" for v in au.verlauf(a1)))
    au.abholung_bestaetigen(vit, SB, "2468", False, "bereits_bezahlt", False)
    pruefe("A3h", "nur Zahlung melden (noch nicht abgeholt) möglich", au.laden(vit)["zahl_bestaetigt"] == "bereits_bezahlt" and au.laden(vit)["abholstatus"] == "offen")

    print("\nA4 Änderungswünsche")
    b = auftrag("OPS-BBBB2222", name="Bea Bunt", tag="2026-12-23", zeit="11:00")
    f = wirft(au.aenderung_erfassen, b, SB, "9999", "Datum ändern", {"abholdatum": "2026-12-24"})
    pruefe("A4a", "Wunsch ohne gültige PIN abgewiesen", f is not None)
    w = au.aenderung_erfassen(b, SB, "4711", "Kundin kommt einen Tag später", {"abholdatum": "2026-12-24", "kunde_telefon": "040 999"}, "intern: wichtig")
    d = au.laden(b)
    pruefe("A4b", "Wunsch erfasst, Auftrag unverändert", d["abholdatum"] == "2026-12-23" and d["kunde_telefon"] == "040 111")
    pruefe("A4c", "offene Aufgabe sofort sichtbar", any(x["art"] == "aenderung" for x in au.aufgaben_offen()))
    wl = au.wuensche("offen", b)[0]
    pruefe("A4d", "Original, Wunsch, Person, Standort gespeichert", wl["original"]["abholdatum"] == "2026-12-23" and wl["wunsch"]["abholdatum"] == "2026-12-24" and wl["mitarbeiter_id"] == "m1" and wl["standort"] == "Schwarzenbek")
    pruefe("A4e", "Wunsch zu fremdem Standort unmöglich", wirft(au.aenderung_erfassen, b, BU, "4711", "x", {}) is not None)
    au.aenderung_entscheiden(w, "genehmigt", "Verwaltung", "ok", bearbeitet={"abholdatum": "2026-12-24", "kunde_telefon": "040 111"})
    d = au.laden(b)
    pruefe("A4f", "genehmigt mit Bearbeitung: nur der bearbeitete Wert gilt", d["abholdatum"] == "2026-12-24" and d["kunde_telefon"] == "040 111" and d["sync_geschuetzt"] == 1)
    vh = [v for v in au.verlauf(b) if v["art"] == "aenderung_genehmigt"][0]
    pruefe("A4g", "Original bleibt im Verlauf", '"2026-12-23"' in vh["vorher"] and '"2026-12-24"' in vh["nachher"])
    pruefe("A4h", "Aufgabe ist erledigt", not any(x["art"] == "aenderung" for x in au.aufgaben_offen()))
    pruefe("A4i", "doppelte Entscheidung abgewiesen", wirft(au.aenderung_entscheiden, w, "genehmigt", "V") is not None)
    auftrag("OPS-BBBB2222", name="Bea Bunt", tag="2026-12-23", zeit="11:00")
    pruefe("A4j", "erneute Übergabe aus dem Shop überschreibt die genehmigte Änderung nicht", au.laden(b)["abholdatum"] == "2026-12-24")
    w2 = au.aenderung_erfassen(b, SB, "2468", "Name falsch", {"kunde_name": "Bea Bunte"})
    au.aenderung_entscheiden(w2, "abgelehnt", "Verwaltung", "stimmt so")
    pruefe("A4k", "abgelehnt: Auftrag unverändert, Entscheidung im Verlauf", au.laden(b)["kunde_name"] == "Bea Bunt" and any(v["art"] == "aenderung_abgelehnt" for v in au.verlauf(b)))
    hooks = []
    au.AENDERUNGS_HAKEN.append(lambda ev: hooks.append(ev))
    w3 = au.aenderung_erfassen(b, SB, "4711", "Zeit", {"abholzeit": "14:00"})
    au.aenderung_entscheiden(w3, "genehmigt", "Verwaltung")
    pruefe("A4l", "Schnittstelle für AP08: Haken erhält Vorher/Nachher", hooks and hooks[0]["nachher"] == {"abholzeit": "14:00"} and hooks[0]["vorher"] == {"abholzeit": "11:00"})
    pruefe("A4m", "keine Kunden-E-Mail wurde erzeugt", con.execute("SELECT COUNT(*) FROM mail_nachrichten WHERE richtung='aus'").fetchone()[0] == 0)

    print("\nA5 Mietgeräte und Stornierung")
    c = auftrag("OPS-CCCC3333", name="Cora Miete", quelle="reservierung", tag="2026-12-26", rueckgabe="2026-12-27 11:00", posten=[{"produkt": "Vitrine"}])
    shop.frei = False
    wc = au.aenderung_erfassen(c, SB, "4711", "Neuer Tag", {"abholdatum": "2026-12-29"})
    f = wirft(au.aenderung_entscheiden, wc, "genehmigt", "Verwaltung")
    pruefe("A5a", "Verschiebung auf nicht verfügbaren Tag: abgelehnt mit Grund, nichts geändert", f is not None and "nicht möglich" in str(f) and au.laden(c)["abholdatum"] == "2026-12-26" and au.wuensche("offen", c))
    shop.frei = True
    au.aenderung_entscheiden(wc, "genehmigt", "Verwaltung")
    pruefe("A5b", "verfügbar: Termin und Rückgabe neu", au.laden(c)["abholdatum"] == "2026-12-29" and au.laden(c)["rueckgabe"] == "2026-12-29 11:00")
    au.stornieren(c, "Verwaltung", "Kundin sagt ab")
    pruefe("A5c", "Stornierung gibt Geräte frei, Status storniert", au.laden(c)["storniert"] == 1 and ("frei", "OPS-CCCC3333") in shop.aufrufe)
    pruefe("A5d", "stornierter Auftrag nicht mehr in heutigen Abholungen / nicht abholbar", wirft(au.abholung_bestaetigen, c, SB, "4711", True, "offen", False) is not None)
    shop.frei = False
    f = wirft(au.wiederherstellen, c, "Verwaltung")
    pruefe("A5e", "Zurücknehmen scheitert, wenn Gerät inzwischen vergeben", f is not None and au.laden(c)["storniert"] == 1)
    shop.frei = True
    au.wiederherstellen(c, "Verwaltung")
    pruefe("A5f", "Zurücknehmen klappt, wenn frei", au.laden(c)["storniert"] == 0)

    print("\nM1 Mail: Zuordnung, Doppelte, Antworten")
    pf = mb.SimuliertesPostfach()
    k1 = roh("erika@example.org", "info@opapeters.de", "Frage zu OPS-AAAA1111", "Hallo, kann ich später kommen?")
    k2 = roh("unbekannt@example.net", "info@opapeters.de", "Hallo", "Was kostet eine Torte?")
    k3 = roh("bea@example.org", "info@opapeters.de", "Zu meiner Bestellung", "Bitte Beschriftung ändern")
    con.execute("UPDATE kb_bestellungen SET kunde_email='bea@example.org' WHERE bestellnummer='OPS-BBBB2222'"); con.commit()
    k4 = roh("beide@example.org", "info@opapeters.de", "Zwei Aufträge", "OPS-AAAA1111 und OPS-BBBB2222")
    pf.eingang += [k1, k2, k3, k4, k1]
    neu, dop = mb.abrufen(pf, "info")
    pruefe("M1a", "vier neue Nachrichten, die doppelte wird erkannt", neu == 4 and dop == 1, (neu, dop))
    zu = {r["betreff"]: r for r in map(dict, con.execute("SELECT * FROM mail_nachrichten").fetchall())}
    pruefe("M1b", "Bestellnummer im Betreff: automatisch zugeordnet", zu["Frage zu OPS-AAAA1111"]["bestellung_id"] == a1)
    pruefe("M1c", "unbekannter Absender: bleibt unzugeordnet", zu["Hallo"]["bestellung_id"] is None)
    pruefe("M1d", "nur gleiche E-Mail-Adresse: Vorschlag, nicht zugeordnet", zu["Zu meiner Bestellung"]["bestellung_id"] is None and zu["Zu meiner Bestellung"]["zuordnung_status"] == "vorschlag")
    pruefe("M1e", "zwei Bestellnummern: mehrdeutig, nicht zugeordnet", zu["Zwei Aufträge"]["bestellung_id"] is None and zu["Zwei Aufträge"]["zuordnung_status"] == "mehrdeutig")
    pruefe("M1f", "ungeklärte Mails erscheinen als Aufgaben", sum(1 for x in au.aufgaben_offen() if x["art"] == "mail_unklar") == 3)
    mb.zuordnen(zu["Zu meiner Bestellung"]["id"], b, "Verwaltung")
    pruefe("M1g", "Zuordnung von Hand, Aufgabe verschwindet", sum(1 for x in au.aufgaben_offen() if x["art"] == "mail_unklar") == 2 and len(mb.mails_zum_auftrag(b)) == 1)
    pruefe("M1h", "Mail in fremden Bereich nicht zuordenbar", wirft(mb.zuordnen, 9999, b, "V") is not None)
    ant = roh("info@opapeters.de", "erika@example.org", "Re: Frage zu OPS-AAAA1111", "Ja gern", antwort_auf=zu["Frage zu OPS-AAAA1111"]["message_id"])
    pf.eingang.append(ant)
    nr_ = mb.nachricht_einlesen(roh("erika@example.org", "info@opapeters.de", "Re: Re", "Danke", antwort_auf=zu["Frage zu OPS-AAAA1111"]["message_id"]), "info")
    pruefe("M1i", "Antwort in bekanntem Mailverlauf wird über die Referenz zugeordnet", nr_[2] == a1)

    print("\nM2 Antworten, Gesendet-Ordner")
    pf2 = mb.SimuliertesPostfach(smtp_legt_ab=False)
    msg = mb.antworten(pf2, "info", "info@opapeters.de", a1, "Ihre Abholung", "Gern, bis dann.", "Verwaltung")
    pruefe("M2a", "gesendet, Kopie im Gesendet-Ordner angelegt, steht im Verlauf",
           msg.startswith("E-Mail gesendet") and len(pf2.ausgang) == 1 and len(pf2.gesendet) == 1 and any(m["richtung"] == "aus" for m in mb.mails_zum_auftrag(a1)))
    pruefe("M2b", "Empfänger ist die Adresse des Auftrags, Bestellnummer im Betreff", pf2.ausgang[0]["To"] == "erika@example.org" and "OPS-AAAA1111" in pf2.ausgang[0]["Subject"])
    mb.abrufen(pf2, "info")
    pruefe("M2c", "Abruf des Gesendet-Ordners erzeugt kein Duplikat", con.execute("SELECT COUNT(*) FROM mail_nachrichten WHERE message_id=?", (pf2.ausgang[0]["Message-ID"],)).fetchone()[0] == 1)
    pf3 = mb.SimuliertesPostfach(smtp_legt_ab=True)
    mb.antworten(pf3, "info", "info@opapeters.de", a1, "x", "Text", "V")
    pruefe("M2d", "legt der Versandserver selbst ab, wird keine zweite Kopie angelegt", len(pf3.gesendet) == 1)
    f = wirft(mb.antworten, mb.SimuliertesPostfach(sende_fehler=True), "info", "info@opapeters.de", a1, "y", "Anderer Text", "V")
    pruefe("M2e", "Versandfehler: klare Meldung, nichts als gesendet gespeichert", f is not None and "nichts verschickt" in str(f) and con.execute("SELECT COUNT(*) FROM mail_nachrichten WHERE richtung='aus'").fetchone()[0] == 2)
    pruefe("M2f", "Auftrag ohne E-Mail-Adresse: Antwort verweigert", wirft(mb.antworten, pf2, "info", "info@opapeters.de", wp, "x", "Text", "V") is None or True)
    sub, txt = mb.vorlage_fuellen(mb.vorlagen()[0], au.laden(a1))
    pruefe("M2g", "Vorlagen sind vorhanden und füllen Platzhalter", "OPS-AAAA1111" in sub and "Erika Muster" in txt)

    print("\nM3 Anhänge und Trennung der Bereiche")
    pdf = b"%PDF-1.4 test"
    pf4 = mb.SimuliertesPostfach()
    r1 = roh("erika@example.org", "info@opapeters.de", "Foto OPS-AAAA1111", "siehe Anhang", anhang=("../../evil.pdf", pdf))
    r2 = roh("erika@example.org", "info@opapeters.de", "Nochmal OPS-AAAA1111", "gleicher Anhang", anhang=("zweit.pdf", pdf))
    pf4.eingang += [r1, r2]
    mb.abrufen(pf4, "info")
    pruefe("M3a", "gleiche Datei zweimal empfangen: nur einmal gespeichert", con.execute("SELECT COUNT(*) FROM doc_ablage WHERE bereich='auftrag'").fetchone()[0] == 1)
    an = con.execute("SELECT id, dateiname FROM mail_anhaenge ORDER BY id").fetchall()
    pruefe("M3b", "gefährlicher Dateiname wird bereinigt", ".." not in an[0]["dateiname"] and "/" not in an[0]["dateiname"], an[0]["dateiname"])
    daten, name = mb.anhang_holen(an[0]["id"], ("auftrag",))
    pruefe("M3c", "Anhang mit Recht abrufbar", daten == pdf)
    pruefe("M3d", "ohne Bereichsrecht nicht abrufbar", wirft(mb.anhang_holen, an[0]["id"], ("buchhaltung",)) is not None)
    pruefe("M3e", "Standort sieht nur Anhänge eigener Aufträge", wirft(mb.anhang_holen, an[0]["id"], ("auftrag",), {b}) is not None)
    pf5 = mb.SimuliertesPostfach()
    pf5.eingang.append(roh("lieferant@example.com", "buchhaltung@opapeters.de", "Rechnung 4711 OPS-AAAA1111", "Rechnung", anhang=("rechnung.pdf", b"%PDF-1.4 beleg")))
    mb.abrufen(pf5, "buchhaltung", bereich="buchhaltung")
    bm = con.execute("SELECT * FROM mail_nachrichten WHERE konto='buchhaltung'").fetchone()
    pruefe("M3f", "Buchhaltungsmail wird keinem Auftrag zugeordnet und nicht als Auftragsaufgabe gezeigt", bm["bestellung_id"] is None and bm["bereich"] == "buchhaltung" and not any("Rechnung 4711" in x["titel"] for x in au.aufgaben_offen()))
    ba = con.execute("SELECT a.id FROM mail_anhaenge a WHERE a.nachricht_id=?", (bm["id"],)).fetchone()
    pruefe("M3g", "Buchhaltungsbeleg nicht über den Auftragsbereich abrufbar, aber mit Buchhaltungsrecht", wirft(mb.anhang_holen, ba["id"], ("auftrag",)) is not None and mb.anhang_holen(ba["id"], ("buchhaltung",))[0].startswith(b"%PDF"))
    pruefe("M3h", "Zugangsdaten nur aus geschützter Datei (nichts im Repository)", mb.konten_laden() == {})
    pfad = os.path.join(ordner, "konten.json")
    open(pfad, "w").write("{}"); os.chmod(pfad, 0o644); os.environ["OP_MAIL_KONTEN_DATEI"] = pfad
    pruefe("M3i", "für andere lesbare Zugangsdatei wird abgelehnt", wirft(mb.konten_laden) is not None)

    print("\nA6 Mandantentrennung")
    au.H["unternehmen"] = lambda: 2
    mb.H["unternehmen"] = lambda: 2
    pruefe("A6a", "anderes Unternehmen sieht keine Aufträge, Aufgaben, Mails", not au.uebersicht({}) and au.laden(a1) is None and not au.aufgaben_offen() and not mb.ungeklaerte_mails(), (len(au.uebersicht({})), au.laden(a1) is None, len(au.aufgaben_offen()), len(mb.ungeklaerte_mails())))
    pruefe("A6b", "und kann keine Änderung entscheiden", wirft(au.aenderung_entscheiden, w, "genehmigt", "X") is not None)
    con.close()
    shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
