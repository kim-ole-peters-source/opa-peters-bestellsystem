#!/usr/bin/env python3
"""Regressionsprüfung mit isolierter SQLite-Datenbank. Keine Live-Zugriffe."""
import sys
import tempfile
from pathlib import Path
from datetime import date as echtes_datum
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch
from collections import Counter
import re
import html

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import kundenbestellungen as kb
import auftraege as au
import navigation as nav
import datenbank as dbk
from auftragswarnung_mobil_test import test_warnungen


class TestDatum(echtes_datum):
    @classmethod
    def today(cls):
        return cls(2026, 12, 17)


def q(**werte):
    return lambda n: str(werte.get(n, ""))


def ids(text):
    return list(map(int, re.findall(r'data-auftrag-id="(\d+)"', text)))


def links(text):
    return [html.unescape(h) for h in re.findall(r'href="([^"]+)"', text)]


def kalender_link(text, datum):
    return html.unescape(re.search(r'data-tag="' + datum + r'"[^>]+href="([^"]+)"', text).group(1))


def datumgruppen(text):
    return re.findall(r'data-abholtag="([^"]*)"', text)


def seitenausgabe(inhalt, pfad):
    icon = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16v16H4z"/></svg>'
    nav_html = nav.untere_leiste_html(pfad, lambda _: True, {}, lambda _: icon)
    return ('<!doctype html><html lang="de"><head><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<style>'+ (ROOT/"static/style.css").read_text() + (ROOT/"static/design.css").read_text() + '</style></head>'
            '<body class="vw mit-seitenleiste"><div class="shell-haupt"><main>'+kb.STIL + inhalt+'</main></div>'
            +nav_html+'<script>'+(ROOT/"static/bedienung.js").read_text()+'</script></body></html>')


def kopf(titel, unter="", aktionen="", reiter=None, aktiv=""):
    return ('<header class="vw-kopf"><div class="vw-kopf-text"><h2>'+kb.esc(titel)+'</h2><p>'+unter+'</p></div>'
            +'<div class="vw-kopf-aktionen">'+aktionen+'</div></header>'
            + ('<div class="vw-reiter" role="navigation" aria-label="Bereiche">' + "".join(
               '<a href="'+kb.esc(url)+'"'+(' aria-current="page"' if key == aktiv else '')+'>'+kb.esc(label)+'</a>'
               for key,label,url in reiter)+'</div>' if reiter else ""))


def aufnehmen(n, datum, *, quelle="webshop", status="offen", produkt="Eistorte", variante="20 cm", menge=1, name=None):
    daten = dict(fremd_id=f"TEST-{n}", bestellnummer=f"TEST-{n}", quelle=quelle, status=status,
                 kunde_name=name or f"Testkundschaft {n}", kunde_telefon="+49 123456789012345", kunde_email="test@example.invalid",
                 abholdatum=datum, abholzeit="11:00", summe=45, posten=[dict(produkt=produkt, variante=variante, menge=menge, einzelpreis=45, gesamtpreis=45)])
    ok, _, bid = kb.aufnehmen(daten)
    assert ok and bid
    return bid


def run_tests(vorschau=None):
    with tempfile.TemporaryDirectory(prefix="opa-ansicht-test-") as tmp, patch.object(kb,"date",TestDatum):
        p = Path(tmp)/"test.db"
        kb.init(str(p))
        con = dbk.verbinden(str(p))
        au.struktur(con)
        con.commit()
        con.close()
        kb.init_ansicht(admin_kopf=kopf)
        a = aufnehmen("A", "2026-12-18", name="Alexandra Sehrlanger-Doppelname <Musterkundin>", produkt="Eistorte mit sehr langer Produktbezeichnung ohne abgeschnittene Varianten")
        b = aufnehmen("B", "2026-12-23", produkt="Eispralinen Mix-Box", variante="24 Stück", menge=2)
        c = aufnehmen("C", "2026-12-23", produkt="Eispralinen Mix-Box", variante="24 Stück", menge=1)
        d = aufnehmen("D", "2026-12-17", quelle="reservierung", produkt="Mobile Eisvitrine", variante="4 Sorten")
        e = aufnehmen("E", "", quelle="eistonne")
        f = aufnehmen("F", "2026-12-16")
        g = aufnehmen("G", "2026-12-23", status="erledigt")
        h = aufnehmen("H", "2027-01-03")
        i = aufnehmen("I", "2026-12-23", produkt="NICHT PRODUZIEREN", menge=10)
        fremd = aufnehmen("FREMD", "2026-12-23", name="Fremdes Unternehmen")
        con = dbk.verbinden(str(p))
        con.execute("UPDATE kb_bestellungen SET unternehmen_id=2 WHERE id=?", (fremd,))
        con.execute("UPDATE kb_bestellungen SET storniert=1 WHERE id=?", (i,))
        con.commit()
        con.close()
        # Doppelte Übergabe derselben Testbestellung ändert nur den vorhandenen Auftrag.
        assert aufnehmen("B", "2026-12-23", produkt="Eispralinen Mix-Box", variante="24 Stück", menge=2) == b
        vorher = dbk.verbinden(str(p))
        before = vorher.execute("SELECT COUNT(*) FROM kb_bestellungen").fetchone()[0]
        vorher.close()
        seite = kb.seite_liste(q())
        assert Counter(ids(seite)) == Counter([a,b,c,d,e,f,h,i])
        assert datumgruppen(seite) == ["2026-12-16","2026-12-17","2026-12-18","2026-12-23","2027-01-03",""]
        assert "&lt;Musterkundin&gt;" in seite and "<Musterkundin>" not in seite
        assert "+49 123456789012345" not in seite and "Storniert" in seite and "Fremdes Unternehmen" not in seite
        assert "Offene Vorgänge" not in seite
        print("PASS: Standardansicht, chronologische Gruppen, ohne Datum, Stornos, Mandant, kein Duplikat")
        assert ids(kb.seite_liste(q(sicht="heute"))) == [d]
        assert ids(kb.seite_liste(q(sicht="morgen"))) == [a]
        assert set(ids(kb.seite_liste(q(sicht="woche")))) == {a,b,c,d,i}
        assert ids(kb.seite_liste(q(sicht="erledigt"))) == [g]
        assert g in ids(kb.seite_liste(q(sicht="alle")))
        assert ids(kb.seite_liste(q(quelle="reservierung"))) == [d]
        assert set(ids(kb.seite_liste(q(suche="Eispralinen")))) == {b,c}
        assert ids(kb.seite_liste(q(suche="TEST-NICHT-EXISTENT"))) == []
        print("PASS: heute, morgen, sieben Tage, offen, erledigt, Archiv, Quelle, Suche, leere Treffer")
        kalender = kb.seite_kalender(q(jahr=2026,monat=12,tag="2026-12-23"))
        assert re.search(r'data-tag="2026-12-23" data-anzahl="3"',kalender)
        assert set(ids(kalender)) == {b,c,i}
        assert "Eispralinen Mix-Box · 24 Stück</span><strong>3×" in kalender
        assert "NICHT PRODUZIEREN</span><strong>" not in kalender
        assert "Ohne Abholdatum" not in kalender and "ohne Abholdatum" in kalender
        assert 'aria-current="date"' in kalender
        assert len(re.findall(r'data-tag=',kalender)) == 31
        j = kb.seite_kalender(q(jahr=2027,monat=1,tag="2027-01-03"))
        assert ids(j) == [h]
        assert len(re.findall(r'data-tag=', kb.seite_kalender(q(jahr=2028,monat=2)))) == 29
        assert len(re.findall(r'data-tag=', kb.seite_kalender(q(jahr="9999999",monat=99)))) == 31
        assert ids(kb.seite_kalender(q(jahr=2026,monat=12,tag="2026-12-20"))) == []
        assert ids(kb.seite_kalender(q(jahr=2026,monat=12,tag="2026-12-23",sicht="erledigt"))) == [g]
        assert ids(kb.seite_kalender(q(jahr=2026,monat=12,tag="2026-12-23",suche="Eispralinen",quelle="webshop"))) == [b,c]
        assert 'data-anzahl="0"' in kb.seite_kalender(q(jahr=2026,monat=11,sicht="heute"))
        print("PASS: Monatsgrenzen, Schaltjahr, ungültige Daten, Tagesauswahl, echte Mengen und Filter")
        test_link = next(u for u in links(kalender) if u.startswith("/admin/kundenbestellung?") and parse_qs(urlsplit(u).query)["id"] == [str(b)])
        rueck = parse_qs(urlsplit(test_link).query)["rueck"][0]
        ziel = kb._rueck_ziel(rueck)
        assert urlsplit(ziel).path == kb.KALENDERPFAD
        assert parse_qs(urlsplit(ziel).query)["tag"] == ["2026-12-23"]
        detail = kb.seite_detail(b,q(rueck=rueck))
        assert ziel in links(detail) and "+49 123456789012345" in detail
        assert 'name="rueck"' in detail
        assert kb._rueck_ziel("ansicht=https://example.invalid&jahr=2026").startswith(kb.LISTENPFAD+"?")
        assert parse_qs(urlsplit(kalender_link(kalender,"2026-12-18")).query)["tag"] == ["2026-12-18"]
        print("PASS: Auftragslinks, Telefon im Detail, sichere Rückkehr zum Kalendertag")
        nachher = dbk.verbinden(str(p))
        assert nachher.execute("SELECT COUNT(*) FROM kb_bestellungen").fetchone()[0] == before
        nachher.close()
        if vorschau:
            vorschau.mkdir(parents=True,exist_ok=True)
            (vorschau/"liste.html").write_text(seitenausgabe(seite,kb.LISTENPFAD))
            (vorschau/"kalender.html").write_text(seitenausgabe(kalender,kb.KALENDERPFAD))
        # Lasttest: >300 offene Aufträge an einem Tag, kein stilles Abschneiden.
        for n in range(310):
            aufnehmen(f"LAST-{n}", "2026-12-24", produkt="Eispralinen")
        last = kb.seite_liste(q())
        assert len(ids(last)) == 318 and len(set(ids(last))) == 318
        last_k = kb.seite_kalender(q(jahr=2026,monat=12,tag="2026-12-24"))
        assert len(ids(last_k)) == 310 and 'data-tag="2026-12-24" data-anzahl="310"' in last_k
        print("PASS: 318 offene Aufträge vollständig; 310 am gleichen Kalendertag")


if __name__ == "__main__":
    test_warnungen()
    run_tests(Path(sys.argv[sys.argv.index("--vorschau")+1]) if "--vorschau" in sys.argv else None)
