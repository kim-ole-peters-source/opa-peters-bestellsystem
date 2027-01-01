#!/usr/bin/env python3
"""„Neu eingegangen“ (30.12.2026) im laufenden Programm: ein neuer Auftrag steht oben, bis er angesehen und gedruckt oder abgelegt ist.

Nur künstliche Daten, eigener Port.   Aufruf: python3 werkzeuge/neue_auftraege_web.py [--fotos <Ordner>]
"""
import os
import re
import shutil
import signal
import sqlite3
import sys
from datetime import date, timedelta

os.environ.setdefault("LASTTEST_PORT", "8786")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HIER, os.path.join(HIER, "werkzeuge")]
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402
import auftraege as au  # noqa: E402

DATEN = "/tmp/op-neue-auftraege"
T.DATEN, T.DB = DATEN, DATEN + "/bestellsystem.db"
sql, sql_w, ins = T.sql, T.sql_w, T.ins
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
HEUTE = date.fromisoformat(au.heute())
LISTE = "/admin/kundenbestellungen"
ERG = []


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{detail}]" if not ok else ""))


def vor(**k):
    return (au.jetzt() - timedelta(**k)).strftime("%Y-%m-%d %H:%M:%S")


def auftrag(nr, name, tage, seit, produkt="Eistorte Nuss (20 cm)", unternehmen=1, standort="Schwarzenbek", neu=True, **mehr):
    tag = (HEUTE + timedelta(days=tage)).isoformat()
    bid = ins("kb_bestellungen", fremd_id=nr, bestellnummer=nr, eingegangen_am=seit, kunde_name=name, abholdatum=tag, unternehmen_id=unternehmen, status=mehr.pop("status", "offen"),
              standort=standort, summe=45, quelle=mehr.pop("quelle", "webshop"), **mehr)
    ins("kb_posten", bestellung_id=bid, unternehmen_id=unternehmen, produkt=produkt, menge=1, einzelpreis=45, gesamtpreis=45)
    if neu:
        ins("auf_aufgaben", unternehmen_id=unternehmen, art="neue_bestellung", bezug_id=bid, titel=f"{nr} – {name}", erstellt_am=seit)
    return bid


def seite(cookie, pfad=LISTE):
    return lt.ruf(pfad, cookie=cookie)[1]


def ids(text):
    return [int(x) for x in re.findall(r'data-auftrag-id="(\d+)"', text)]


def teile(text):
    """-> (Aufträge oben, Aufträge in den Tagen)"""
    oben, _, unten = text.partition('<div class="kb-tagesliste">')
    return ids(oben), ids(unten)


def senden(cookie, aktion, bid, von=LISTE):
    _, t, _ = lt.ruf("/admin/auftraege", cookie=cookie)
    return lt.ruf("/admin/auftraege/aktion", {"aktion": aktion, "id": bid, "op_merkmal": lt.merkmal(t)}, cookie=cookie)


def aufgabe(bid):
    return sql("SELECT angesehen_am, angesehen_von, erledigt_am, erledigt_von FROM auf_aufgaben WHERE art='neue_bestellung' AND bezug_id=?", bid)[0]


def verlauf(bid):
    return [z[0] for z in sql("SELECT art FROM kb_verlauf WHERE bestellung_id=? ORDER BY id", bid)]


def main():
    print("\nN0 Umstellung eines alten Datenbestands")
    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE auf_aufgaben (id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, art TEXT NOT NULL, bezug_id INTEGER NOT NULL, titel TEXT, "
                "erstellt_am TEXT NOT NULL, erledigt_am TEXT, erledigt_von TEXT, UNIQUE(art, bezug_id))")
    for art, bezug, seit in (("neue_bestellung", 1, vor(days=30)), ("neue_bestellung", 2, vor(days=2)), ("rechnung", 1, vor(days=30))):
        con.execute("INSERT INTO auf_aufgaben (art, bezug_id, erstellt_am) VALUES (?,?,?)", (art, bezug, seit))
    for t in ("kb_bestellungen", "kb_posten", "kb_geloescht"):
        con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY)")
    au.struktur(con)
    offen = lambda: [tuple(z) for z in con.execute("SELECT art, bezug_id FROM auf_aufgaben WHERE erledigt_am IS NULL ORDER BY id")]
    melde("N0a", "schon verfallene Hinweise geschlossen, jüngere und Rechnungswünsche bleiben offen", offen() == [("neue_bestellung", 2), ("rechnung", 1)], offen())
    con.execute("UPDATE auf_aufgaben SET erstellt_am=? WHERE bezug_id=2", (vor(days=20),))
    au.struktur(con)
    melde("N0b", "spätere Programmstarts schließen nichts mehr", ("neue_bestellung", 2) in offen(), offen())
    con.close()

    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    os.environ["LASTTEST_SERVERLOG"] = DATEN + "/server.log"
    pr = lt.starten(HIER, DATEN, {"SUCHE_INTERVALL": "600", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""})
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")

        print("\nN1 Bereich oben")
        alt = auftrag("N-1", "Anna Beispiel", 1, vor(days=3), neu=False)
        clara = auftrag("N-2", "Clara Probe", 1, vor(minutes=12))
        gisela = auftrag("N-3", "Gisela Beispiel", 17, vor(days=1), "Eistonne (100 Becher je Tonne)", quelle="eistonne")
        eva = auftrag("N-4", "Eva Muster", 8, vor(days=20), "Eispralinen Mix-Box (24 Stück)")
        t = seite(chef)
        melde("N1a", "neue Aufträge nur oben (neueste zuerst), übrige nur am Abholtag; auch nach 20 Tagen noch neu", teile(t) == ([clara, gisela, eva], [alt]), teile(t))
        melde("N1b", "Überschrift, Eingang und Schild", "Neu eingegangen (3)" in t and "eingegangen vor 12 Minuten" in t and "gestern um" in t and t.count(">NEU</span>") == 3)
        melde("N1c", "vor dem Ansehen gibt es nur „Ansehen“", "data-neu-druck>" not in t and 'value="ablegen"' not in t)
        start = seite(chef, "/admin")
        melde("N1e", "„Heute“ zählt dieselben drei", re.search(r"<b>3</b><span>neue Aufträge ansehen", start) is not None)

        print("\nN2 Ansehen, Drucken, Ablegen")
        akte = seite(chef, f"/admin/kundenbestellung?id={clara}")
        erst = aufgabe(clara)
        melde("N2a", "Öffnen merkt Zeit und Person, Auftrag bleibt neu", erst[0] and erst[1] and not erst[2] and "kb-neu-hinweis" in akte, tuple(erst))
        t = seite(chef)
        melde("N2b", "danach oben: „Angesehen, noch nicht gedruckt“ mit Drucken und Ablegen", clara in teile(t)[0] and t.count(">Angesehen, noch nicht gedruckt</span>") == 1 and t.count("data-neu-druck>") == 1 and t.count('value="ablegen"') == 1)
        seite(chef, f"/admin/kundenbestellung?id={clara}")
        melde("N2c", "zweites Öffnen ändert den ersten Zeitpunkt nicht", tuple(aufgabe(clara)) == tuple(erst))
        seite(chef, f"/admin/kundenbestellung/druck?id={clara}")
        melde("N2d", "die Druckseite nur anzusehen zählt nicht als gedruckt", not aufgabe(clara)[2])
        _, _, kopf = senden(chef, "ablegen", clara)
        t = seite(chef)
        melde("N2e", "Ablegen: Auftrag steht an seinem Abholtag, Verlauf nennt es", kopf.get("Location", "").startswith(LISTE) and teile(t) == ([gisela, eva], [alt, clara]) and verlauf(clara) == ["abgelegt"], (teile(t), verlauf(clara)))
        senden(chef, "ablegen", clara)
        senden(chef, "gedruckt", clara)
        melde("N2f", "doppelt gesendet: kein zweiter Verlaufseintrag", verlauf(clara) == ["abgelegt"], verlauf(clara))
        melde("N2g", "Akte ohne Hinweis", "kb-neu-hinweis\"" not in seite(chef, f"/admin/kundenbestellung?id={clara}"))

        print("\nN3 Filter, Suche, Kalender")
        melde("N3a", "Filter „Morgen“: neue bleiben oben sichtbar", teile(seite(chef, LISTE + "?sicht=morgen")) == ([gisela, eva], [alt, clara]))
        hier = auftrag("N-9", "Nur <b>Heute</b>", 0, vor(minutes=1))
        t = seite(chef, LISTE + "?sicht=heute")
        melde("N3b", "einziger Auftrag des Tages ist neu: Hinweis, dass er oben steht", teile(t) == ([hier, gisela, eva], []) and "Neue Aufträge stehen oben" in t, teile(t))
        melde("N3f", "Kundenname wird nicht als Code ausgeführt", "Nur &lt;b&gt;Heute" in t and "Nur <b>Heute" not in t)
        sql_w("DELETE FROM auf_aufgaben WHERE bezug_id=?", hier)
        sql_w("DELETE FROM kb_posten WHERE bestellung_id=?", hier)
        sql_w("DELETE FROM kb_bestellungen WHERE id=?", hier)
        t = seite(chef, LISTE + "?suche=Gisela")
        melde("N3c", "Suche: Treffer am Abholtag mit Schild, kein Bereich oben", teile(t) == ([], [gisela]) and ">NEU</span>" in t, teile(t))
        t = seite(chef, LISTE + "?quelle=webshop")
        melde("N3d", "Quelle: nur Treffer dieser Quelle", teile(t) == ([], [alt, clara, eva]), teile(t))
        tag = HEUTE + timedelta(days=17)
        t = seite(chef, f"{LISTE}/kalender?jahr={tag.year}&monat={tag.month}&tag={tag}")
        melde("N3e", "Kalender zeigt den Auftrag mit Schild", gisela in ids(t) and ">NEU</span>" in t)

        print("\nN4 Erledigt, storniert, Rechte, Unternehmen")
        erl, sto = auftrag("N-5", "Erledigt", 2, vor(hours=2), status="erledigt"), auftrag("N-6", "Storniert", 2, vor(hours=2), storniert=1)
        fremd = auftrag("N-7", "Fremdes Unternehmen", 2, vor(hours=2), unternehmen=2)
        t = seite(chef, LISTE + "?sicht=alle")
        melde("N4a", "erledigte und stornierte sind nicht neu", teile(t)[0] == [gisela, eva] and {erl, sto} <= set(teile(t)[1]), teile(t))
        senden(chef, "ablegen", fremd)
        seite(chef, f"/admin/kundenbestellung?id={fremd}")
        melde("N4b", "Auftrag eines anderen Unternehmens: unsichtbar und unveränderbar", fremd not in ids(t) and not aufgabe(fremd)[0] and not aufgabe(fremd)[2], tuple(aufgabe(fremd)))
        st, _, kopf = senden("", "ablegen", gisela)
        melde("N4c", "ohne Anmeldung wirkungslos", not aufgabe(gisela)[2], (st, kopf.get("Location")))
        lt.ruf("/admin/auftraege/aktion", {"aktion": "ablegen", "id": gisela}, cookie=chef)
        melde("N4d", "ohne Formularmerkmal wirkungslos", not aufgabe(gisela)[2])
        senden(chef, "ablegen", 999999)
        melde("N4e", "unbekannter Auftrag: kein Absturz", lt.ruf(LISTE, cookie=chef)[0] == 200)

        for o in ("schwarzenbek", "buechen"):
            if not sql("SELECT 1 FROM unternehmen_standorte WHERE unternehmen_id=1 AND standort_id=?", o):
                sql_w("INSERT INTO unternehmen_standorte (unternehmen_id, standort_id) VALUES (1, ?)", o)
        nur = T.konto("leitung@example.invalid", "standortleitung", zusatz=["kundenauftraege.verwalten"])
        T.senden(chef, "/admin/benutzer/standorte", {"benutzer_id": nur, "unternehmen_id": 1, "standort_buechen": "1"}, "/admin/benutzer")
        leitung, _ = T.anmelden("leitung@example.invalid")
        buechen = auftrag("N-10", "Auftrag Büchen", 3, vor(minutes=5), standort="buechen")
        t = seite(leitung)
        melde("N4f", "auf Büchen beschränktes Konto sieht oben nur den Auftrag aus Büchen", ids(t) == [buechen], ids(t))
        senden(leitung, "ablegen", gisela)
        seite(leitung, f"/admin/kundenbestellung?id={gisela}")
        melde("N4g", "und kann fremde Aufträge weder ansehen noch ablegen", not aufgabe(gisela)[0] and not aufgabe(gisela)[2], tuple(aufgabe(gisela)))
        senden(leitung, "ablegen", buechen)
        melde("N4h", "den eigenen kann es ablegen", bool(aufgabe(buechen)[2]))

        print("\nN5 Im Browser")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            br = p.chromium.launch(executable_path="/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None, args=["--no-sandbox"])
            fehler = []
            name, wert = chef.split("=", 1)

            def kontext(breite, hoehe):
                k = br.new_context(viewport={"width": breite, "height": hoehe}, device_scale_factor=1.5 if FOTOS else 1)
                k.add_cookies([{"name": name, "value": wert, "url": lt.BASIS}])
                s = k.new_page()
                s.on("pageerror", lambda x: fehler.append(str(x)[:150]))
                return k, s
            hanna = auftrag("N-8", "Hanna Musterfrau-Langername", 1, vor(minutes=3))
            seite(chef, f"/admin/kundenbestellung?id={eva}")
            for breite, hoehe, datei in ((1280, 1100, "liste-computer.png"), (390, 900, "liste-handy.png"), (360, 800, "")):
                k, s = kontext(breite, hoehe)
                s.goto(lt.BASIS + LISTE)
                s.wait_for_timeout(500)
                m = s.evaluate("""() => ({q: document.documentElement.scrollWidth - innerWidth, raus: [...document.querySelectorAll('.kb-neu *')].filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline').length,
                    klein: [...document.querySelectorAll('.kb-neu-knoepfe .button')].filter(e => e.getBoundingClientRect().height < 40).length, oben: document.querySelector('.kb-neu').getBoundingClientRect().top < document.querySelector('.kb-filter').getBoundingClientRect().top})""")
                melde(f"N5-{breite}", "Bereich über der Liste, nichts abgeschnitten, Knöpfe groß genug", m["q"] <= 1 and not m["raus"] and not m["klein"] and m["oben"], m)
                if FOTOS and datei:
                    os.makedirs(FOTOS, exist_ok=True)
                    s.screenshot(path=os.path.join(FOTOS, datei), full_page=breite < 600)
                    s.goto(f"{lt.BASIS}/admin/kundenbestellung?id={eva}")
                    s.wait_for_timeout(400)
                    s.screenshot(path=os.path.join(FOTOS, datei.replace("liste", "auftrag")))
                k.close()
            k, s = kontext(1280, 900)
            k.add_init_script("window.print = () => { window.dispatchEvent(new Event('beforeprint')); window.dispatchEvent(new Event('afterprint')); };")
            s.goto(lt.BASIS + LISTE)
            with k.expect_page() as neu:
                s.click(f'[data-auftrag-id="{eva}"] [data-neu-druck]')
            d = neu.value
            d.wait_for_load_state()
            d.wait_for_timeout(800)
            melde("N5a", "„Drucken“ öffnet den Druckdialog und gilt dann als gedruckt", aufgabe(eva)[2] and verlauf(eva) == ["gedruckt"], (tuple(aufgabe(eva)), verlauf(eva)))
            d.close()
            s.evaluate("window.dispatchEvent(new Event('focus'))")
            s.wait_for_timeout(1500)
            melde("N5b", "zurück in der Liste steht er ohne Neuladen von Hand an seinem Tag", s.locator(f'.kb-neu [data-auftrag-id="{eva}"]').count() == 0 and s.locator(f'.kb-tagesliste [data-auftrag-id="{eva}"]').count() == 1)
            s.click(f'.kb-neu [data-auftrag-id="{hanna}"] >> text=Ansehen')
            s.wait_for_load_state()
            s.click(".kb-neu-hinweis button:has-text('Ablegen')")
            s.wait_for_load_state()
            melde("N5c", "Ansehen, dann Ablegen in der Auftragsakte führt zurück zur Liste", LISTE in s.url and "Auftrag abgelegt" in s.content() and bool(aufgabe(hanna)[2]), s.url)
            melde("N5z", "keine Skriptfehler", not fehler, fehler)
            br.close()
        senden(chef, "ablegen", gisela)
        t = seite(chef)
        melde("N6", "alles abgearbeitet: Bereich verschwindet", '<section class="kb-neu"' not in t and teile(t)[0] == [])
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)
    print(f"\n{sum(ERG)} von {len(ERG)} bestanden")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
