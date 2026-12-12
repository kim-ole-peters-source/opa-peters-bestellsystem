#!/usr/bin/env python3
"""AP07-Nachbesserungen (Test): gleichzeitige Entscheidungen, Fehler zwischen Teilschritten, dauerhafte Aktualisierungs-Warteschlange,
Versandstatus bei E-Mails. Nur künstliche Daten, simuliertes Postfach, keine echten Mails.

Aufruf:  python3 werkzeuge/nachbesserungstest.py
"""
import os
import shutil
import sys
import tempfile
import threading
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
import datenbank as dbk  # noqa: E402
import kundenbestellungen as kb  # noqa: E402
import auftraege as au  # noqa: E402
import mailbasis as mb  # noqa: E402
from auftragstest import pin_fake, auftrag  # noqa: E402

ERG = []


def pruefe(nr, text, bed, detail=""):
    ERG.append(bool(bed))
    print(("  OK   " if bed else "  FEHLER ") + f"{nr} {text}" + (f"  [{detail}]" if detail and not bed else ""))


class Shop:
    """Simulierter Shop: Umbuchung mit Verzögerung, steuerbare Fehler."""

    def __init__(self):
        self.aufrufe, self.verzoegerung, self.frei_nur_n = [], 0.0, None
        self.freigabe_fehler = False
        self.reserv_ok = True

    def reservierung_umbuchen(self, nr, tag, tage=None):
        time.sleep(self.verzoegerung)
        self.aufrufe.append(("umbuchen", nr, tag))
        if self.frei_nur_n is not None:
            self.frei_nur_n -= 1
            if self.frei_nur_n < 0:
                return False, "ausgebucht", ""
        return True, "", tag + " 11:00"

    def geraete_freigeben(self, nr):
        if self.freigabe_fehler:
            raise OSError("Shop nicht erreichbar")
        self.aufrufe.append(("frei", nr))
        return 1

    def geraete_wieder_reservieren(self, nr):
        self.aufrufe.append(("res", nr))
        return (self.reserv_ok, "" if self.reserv_ok else "ausgebucht")


def parallel(n, f, *a):
    erg = []

    def lauf():
        try:
            erg.append(("ok", f(*a)))
        except Exception as e:
            erg.append(("fehler", str(e)))
    ts = [threading.Thread(target=lauf) for _ in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return erg


def main():
    ordner = tempfile.mkdtemp(prefix="nbtest-")
    db = os.path.join(ordner, "t.db")
    dbk.einrichten(db)
    kb.init(db)
    shop = Shop()
    au.init(db, kb, {"unternehmen": lambda: 1, "pin_zuordnen": pin_fake, "onlineshop": shop,
                     "get_locations": lambda: [{"id": "sb", "name": "Schwarzenbek"}]})
    mb.init(db, os.path.join(ordner, "ablage"), {"unternehmen": lambda: 1})
    con = dbk.verbinden(db)
    SB = ("sb", "Schwarzenbek")

    def vit(nr):
        return auftrag(nr, quelle="reservierung", rueckgabe="2026-12-21 11:00", posten=[{"produkt": "Vitrine", "menge": 1, "produktart": "vitrine"}])

    def wunsch(bid, tag):
        au.aenderung_erfassen(bid, SB, "4711", "Anderer Tag", {"abholdatum": tag})
        return au.wuensche("offen", bid)[-1]["id"]

    print("\nN1 Gleichzeitige Entscheidung über denselben Änderungswunsch")
    b1 = vit("OPS-NB000001")
    w1 = wunsch(b1, "2026-12-24")
    shop.verzoegerung = 0.2
    erg = parallel(5, au.aenderung_entscheiden, w1, "genehmigt", "Chef")
    shop.verzoegerung = 0
    pruefe("N1a", "genau eine Entscheidung wird übernommen", sum(1 for s, _ in erg if s == "ok") == 1, erg)
    pruefe("N1b", "Termin im Shop nur einmal umgebucht", sum(1 for x in shop.aufrufe if x[0] == "umbuchen") == 1, shop.aufrufe)
    pruefe("N1c", "Auftrag zeigt den neuen Tag, Verlauf hat genau einen Eintrag", au.laden(b1)["abholdatum"] == "2026-12-24"
           and sum(1 for v in au.verlauf(b1) if v["art"] == "aenderung_genehmigt") == 1)
    pruefe("N1d", "Wunsch steht auf „genehmigt“, Sperre ist wieder frei", au.wuensche(None, b1)[-1]["status"] == "genehmigt"
           and con.execute("SELECT sperre_bis FROM kb_bestellungen WHERE id=?", (b1,)).fetchone()[0] is None)
    w1b = wunsch(b1, "2026-12-27")
    erg = parallel(4, au.aenderung_entscheiden, w1b, "abgelehnt", "Chef")
    pruefe("N1e", "gleichzeitiges Ablehnen: ebenfalls nur einmal", sum(1 for s, _ in erg if s == "ok") == 1)

    print("\nN2 Zwei verschiedene Wünsche zum selben Auftrag gleichzeitig")
    wa, wb = wunsch(b1, "2026-12-28"), wunsch(b1, "2026-12-29")
    shop.verzoegerung = 0.3
    ergebnisse = []
    ts = [threading.Thread(target=lambda wid=wid: ergebnisse.append(_try(au.aenderung_entscheiden, wid, "genehmigt", "Chef"))) for wid in (wa, wb)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    shop.verzoegerung = 0
    pruefe("N2a", "nur einer läuft, der andere bekommt „wird gerade bearbeitet“", sorted(s for s, _ in ergebnisse) == ["fehler", "ok"] and any("gerade" in m for s, m in ergebnisse if s == "fehler"), ergebnisse)
    tag_kb = au.laden(b1)["abholdatum"]
    letzter_shop_tag = [x[2] for x in shop.aufrufe if x[0] == "umbuchen"][-1]
    pruefe("N2b", "Kundenauftrag und Gerätebuchung stimmen überein", tag_kb == letzter_shop_tag, (tag_kb, letzter_shop_tag))
    offene = [w for w in au.wuensche("offen", b1)]
    pruefe("N2c", "der verdrängte Wunsch bleibt offen und kann danach entschieden werden", len(offene) == 1 and au.aenderung_entscheiden(offene[0]["id"], "abgelehnt", "Chef"))

    print("\nN3 Fehler zwischen den Teilschritten")
    b3 = vit("OPS-NB000003")
    w3 = wunsch(b3, "2026-12-26")
    orig = au.verlauf_schreiben

    def kaputt(*a, **k):
        raise RuntimeError("Datenbank gestört (Test)")
    au.verlauf_schreiben = kaputt
    try:
        erg = _try(au.aenderung_entscheiden, w3, "genehmigt", "Chef")
    finally:
        au.verlauf_schreiben = orig
    pruefe("N3a", "Fehler nach der Umbuchung: Termin wird im Shop zurückgebucht, Auftrag unverändert", erg[0] == "fehler" and au.laden(b3)["abholdatum"] == "2026-12-20"
           and shop.aufrufe[-1] == ("umbuchen", "OPS-NB000003", "2026-12-20"), shop.aufrufe[-2:])
    pruefe("N3b", "der Wunsch ist wieder offen und erneut entscheidbar", au.wuensche("offen", b3)[0]["status"] == "offen")
    shop.frei_nur_n = 1                      # Umbuchung klappt, die Rückbuchung nicht
    au.verlauf_schreiben = kaputt
    try:
        erg = _try(au.aenderung_entscheiden, w3, "genehmigt", "Chef")
    finally:
        au.verlauf_schreiben = orig
    offen = [a for a in au.aufgaben_offen() if a["art"] == "nacharbeit"]
    pruefe("N3c", "misslungene Rückbuchung bleibt NICHT unbemerkt: Meldung und offene Aufgabe", erg[0] == "fehler" and "zurückgebucht" in erg[1] and len(offen) == 1, (erg, offen))
    shop.frei_nur_n = None
    ok, rest = au.nacharbeit_verarbeiten()
    pruefe("N3d", "Nacharbeit bucht den Termin zurück und verschwindet", ok == 1 and rest == 0 and not [a for a in au.aufgaben_offen() if a["art"] == "nacharbeit"]
           and shop.aufrufe[-1] == ("umbuchen", "OPS-NB000003", "2026-12-20"))

    print("\nN4 Stornieren und Wiederherstellen")
    b4 = vit("OPS-NB000004")
    shop.aufrufe.clear()
    erg = parallel(4, au.stornieren, b4, "Chef", "Test")
    pruefe("N4a", "gleichzeitiges Stornieren: genau einmal, Geräte nur einmal freigegeben", sum(1 for s, _ in erg if s == "ok") == 1 and shop.aufrufe.count(("frei", "OPS-NB000004")) == 1, (erg, shop.aufrufe))
    shop.reserv_ok = False
    f = _try(au.wiederherstellen, b4, "Chef")
    pruefe("N4b", "Geräte inzwischen vergeben: Zurücknehmen verweigert, Auftrag bleibt storniert", f[0] == "fehler" and au.laden(b4)["storniert"] == 1)
    shop.reserv_ok = True
    shop.aufrufe.clear()
    erg = parallel(4, au.wiederherstellen, b4, "Chef")
    pruefe("N4c", "gleichzeitiges Zurücknehmen: genau einmal", sum(1 for s, _ in erg if s == "ok") == 1 and au.laden(b4)["storniert"] == 0, erg)
    au.stornieren(b4, "Chef")
    shop.aufrufe.clear()
    au.verlauf_schreiben = kaputt
    try:
        f = _try(au.wiederherstellen, b4, "Chef")
    finally:
        au.verlauf_schreiben = orig
    pruefe("N4d", "Fehler beim Speichern: reservierte Geräte werden wieder freigegeben", f[0] == "fehler" and au.laden(b4)["storniert"] == 1 and ("frei", "OPS-NB000004") in shop.aufrufe, shop.aufrufe)
    b5 = vit("OPS-NB000005")
    shop.freigabe_fehler = True
    meldung = au.stornieren(b5, "Chef")
    pruefe("N4e", "Freigabe der Geräte misslingt: Auftrag storniert, Hinweis und offene Aufgabe", "ACHTUNG" in meldung and au.laden(b5)["storniert"] == 1
           and any(a["art"] == "nacharbeit" for a in au.aufgaben_offen()))
    shop.freigabe_fehler = False
    ok, rest = au.nacharbeit_verarbeiten()
    pruefe("N4f", "Wiederholung gibt die Geräte frei", ok >= 1 and rest == 0 and ("frei", "OPS-NB000005") in shop.aufrufe)

    print("\nN5 Dauerhafte Warteschlange für Folgearbeiten (Produktionsplanung)")
    gesehen, modus = [], {"fehler": True}

    def handler(bid, uid):
        gesehen.append(bid)
        if modus["fehler"]:
            raise RuntimeError("Produktionsplanung nicht erreichbar")
    au.AKTUALISIERER.append(handler)
    b6 = auftrag("WP-NB6001")
    fehler = au.aktualisierung_fehler()
    pruefe("N5a", "Neuer Auftrag: Abgleich fehlgeschlagen, bleibt dauerhaft offen und ist sichtbar", len(fehler) >= 1 and "nicht erreichbar" in (fehler[-1]["letzter_fehler"] or ""), fehler)
    con.execute("UPDATE auf_aktualisierung SET naechster_versuch='2000-01-01 00:00:00'")
    con.commit()
    modus["fehler"] = False
    ok, fehl = au.aktualisierung_verarbeiten(nur_faellige=True)
    pruefe("N5b", "spätere Wiederholung erledigt alles, nichts geht verloren", ok >= 1 and fehl == 0 and not au.aktualisierung_fehler()
           and con.execute("SELECT COUNT(*) FROM auf_aktualisierung WHERE status='offen'").fetchone()[0] == 0)
    gesehen.clear()
    au.manuell_anlegen({"kunde_name": "Telefon", "standort": "Schwarzenbek", "abholdatum": "2026-12-30", "posten": [{"produkt": "Torte", "produktart": "torte"}]}, "Chef")
    pruefe("N5c", "manuell erfasster Auftrag löst den Abgleich aus", len(gesehen) == 1)
    gesehen.clear()
    au.standort_setzen(b6, "Schwarzenbek", "Chef")
    au.stornieren(b6, "Chef")
    au.wiederherstellen(b6, "Chef")
    w6 = wunsch(b6, "2026-12-30")
    au.aenderung_entscheiden(w6, "genehmigt", "Chef")
    pruefe("N5d", "Standortwechsel, Storno, Zurücknahme und genehmigte Änderung lösen je einen Abgleich aus", len(gesehen) == 4, gesehen)
    gesehen.clear()
    kb.loeschen(b6)
    pruefe("N5e", "Löschen eines Auftrags löst den Abgleich aus (Aufgaben dürfen nicht verwaisen)", gesehen == [b6])
    zwischen = {}

    def handler2(bid, uid):
        if not zwischen.get("schon"):
            zwischen["schon"] = True
            c = dbk.verbinden(db)
            with dbk.transaktion(c):
                au.aktualisierung_anfordern(c, bid, "parallel", 1)
            c.close()
    au.AKTUALISIERER[:] = [handler2]
    b7 = auftrag("WP-NB7001")
    st = con.execute("SELECT status FROM auf_aktualisierung WHERE bestell_id=?", (b7,)).fetchone()[0]
    pruefe("N5f", "ändert sich der Auftrag während des Abgleichs, bleibt er offen und wird erneut abgeglichen", st == "offen")
    au.aktualisierung_verarbeiten(bestell_id=b7)
    pruefe("N5g", "zweiter Durchlauf schließt ihn ab", con.execute("SELECT status FROM auf_aktualisierung WHERE bestell_id=?", (b7,)).fetchone()[0] == "erledigt")
    au.AKTUALISIERER.clear()

    print("\nN6 E-Mail-Versand: Status und Schutz vor Doppelversand")
    a = auftrag("OPS-NB600001", mail="kunde@example.org")
    f = _try(mb.antworten, mb.SimuliertesPostfach(sende_fehler=True), "info", "info@opapeters.de", a, "Hallo", "Text eins", "V")
    v = mb.versandliste(a)[0]
    pruefe("N6a", "sicherer Fehlschlag: Status „fehlgeschlagen“, nichts im Verlauf", f[0] == "fehler" and v["wirksam"] == "fehlgeschlagen"
           and con.execute("SELECT COUNT(*) FROM mail_nachrichten WHERE richtung='aus'").fetchone()[0] == 0)
    pf = mb.SimuliertesPostfach()
    mb.versand_wiederholen(pf, "info", v["id"], "V")
    pruefe("N6b", "Wiederholung sendet genau einmal mit derselben Message-ID", len(pf.ausgang) == 1 and pf.ausgang[0]["Message-ID"] == v["message_id"] and mb.versandliste(a)[0]["wirksam"] == "gesendet")
    pruefe("N6c", "ein zweiter Klick auf „Wiederholen“ sendet nichts mehr", _try(mb.versand_wiederholen, pf, "info", v["id"], "V")[0] == "fehler" and len(pf.ausgang) == 1)
    f = _try(mb.antworten, pf, "info", "info@opapeters.de", a, "Hallo", "Text eins", "V")
    pruefe("N6d", "identische Nachricht kurz danach wird nicht noch einmal gesendet", f[0] == "fehler" and len(pf.ausgang) == 1)
    pu = mb.SimuliertesPostfach(sende_fehler="unklar")
    f = _try(mb.antworten, pu, "info", "info@opapeters.de", a, "Zweite", "Text zwei", "V")
    vu = mb.versandliste(a)[0]
    pruefe("N6e", "Abbruch nach dem Senden: Status „unklar“ mit deutlicher Warnung", f[0] == "fehler" and "UNKLAR" in f[1] and vu["wirksam"] == "unklar", f)
    pruefe("N6f", "bei unklarem Stand kein weiterer Versand zu diesem Auftrag, kein Wiederholen", _try(mb.antworten, pf, "info", "info@opapeters.de", a, "Dritte", "Text drei", "V")[0] == "fehler"
           and _try(mb.versand_wiederholen, pf, "info", vu["id"], "V")[0] == "fehler" and len(pf.ausgang) == 1)
    leer = mb.SimuliertesPostfach()
    msg = mb.versand_pruefen(leer, vu["id"])
    pruefe("N6g", "Prüfung ohne Fund im Gesendet-Ordner: bleibt unklar (kein Beweis für „nicht gesendet“)", "Nicht im Gesendet-Ordner" in msg and mb.versandliste(a)[0]["wirksam"] == "unklar")
    pruefe("N6h", "unklarer Versand erscheint in den offenen Punkten", any(x["art"] == "mailversand" for x in au.aufgaben_offen()))
    pu.gesendet.append(pu.ausgang[0].as_bytes())
    mb.versand_pruefen(pu, vu["id"])
    pruefe("N6i", "Fund im Gesendet-Ordner: Status „erfolgreich“, Verlauf im Auftrag nachgeholt", mb.versandliste(a)[0]["wirksam"] == "gesendet" and len(pu.ausgang) == 1
           and any(m["richtung"] == "aus" and "Zweite" in m["betreff"] for m in mb.mails_zum_auftrag(a)))
    f = _try(mb.antworten, mb.SimuliertesPostfach(sende_fehler="unklar"), "info", "info@opapeters.de", a, "Vierte", "Text vier", "V")
    vid = mb.versandliste(a)[0]["id"]
    mb.versand_entscheiden(vid, "nicht_gesendet", "Chef")
    pf4 = mb.SimuliertesPostfach()
    mb.versand_wiederholen(pf4, "info", vid, "Chef")
    pruefe("N6j", "bewusste Entscheidung „nicht gesendet“ erlaubt genau ein erneutes Senden", len(pf4.ausgang) == 1 and mb.versandliste(a)[0]["wirksam"] == "gesendet")
    pa = mb.SimuliertesPostfach()
    pa.ablegen_fehler = True
    mb.antworten(pa, "info", "info@opapeters.de", a, "Fünfte", "Text fünf", "V")
    vz = mb.versandliste(a)[0]
    pruefe("N6k", "Ablage im Gesendet-Ordner scheitert: Versand gilt als erfolgreich, Ablage als ausstehend", vz["wirksam"] == "gesendet" and vz["archiv_status"] == "ausstehend" and vz["nacharbeit"] and len(pa.ausgang) == 1)
    pa.ablegen_fehler = False
    mb.nacharbeit(pa)
    pruefe("N6l", "Nacharbeit legt nur ab, sendet nie neu", mb.versandliste(a)[0]["archiv_status"] == "erledigt" and len(pa.ausgang) == 1 and len(pa.gesendet) == 1)
    orig_ein = mb.nachricht_einlesen

    def ein_kaputt(*x, **k):
        raise RuntimeError("Speicher gestört (Test)")
    mb.nachricht_einlesen = ein_kaputt
    try:
        pe = mb.SimuliertesPostfach()
        meldung = mb.antworten(pe, "info", "info@opapeters.de", a, "Sechste", "Text sechs", "V")
    finally:
        mb.nachricht_einlesen = orig_ein
    pruefe("N6m", "Speicherung im Auftrag scheitert nach dem Versand: Hinweis, keine Doppelsendung möglich", "Auftragsverlauf" in meldung and len(pe.ausgang) == 1 and mb.versandliste(a)[0]["nacharbeit"])
    mb.nacharbeit(pe)
    pruefe("N6n", "Nacharbeit trägt den Verlauf nach, weiterhin genau eine Sendung", not mb.versandliste(a)[0]["nacharbeit"] and len(pe.ausgang) == 1
           and sum(1 for m in mb.mails_zum_auftrag(a) if m["betreff"].startswith("Sechste")) == 1)
    con.execute("UPDATE mail_versand SET status='sendet', versuch_am='2000-01-01 00:00:00' WHERE id=?", (mb.versandliste(a)[0]["id"],))
    con.commit()
    pruefe("N6o", "ein hängengebliebenes „wird gesendet“ gilt als unklar, nicht als Fehlschlag", mb.versandliste(a)[0]["wirksam"] == "unklar")

    print("\nN7 Mandantentrennung der neuen Tabellen")
    au.H["unternehmen"] = lambda: 2
    mb.H["unternehmen"] = lambda: 2
    pruefe("N7a", "anderes Unternehmen sieht weder Versand noch Nacharbeit noch Abgleichsfehler", not mb.versandliste() and not au.aktualisierung_fehler()
           and not [x for x in au.aufgaben_offen() if x["art"] in ("mailversand", "nacharbeit")])
    pruefe("N7b", "und kann fremden Versand weder prüfen noch entscheiden", _try(mb.versand_pruefen, pf, 1)[0] == "fehler" and _try(mb.versand_entscheiden, 1, "gesendet", "X")[0] == "fehler")
    con.close()
    shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


def _try(f, *a):
    try:
        return ("ok", f(*a))
    except Exception as e:
        return ("fehler", str(e))


if __name__ == "__main__":
    sys.exit(main())
