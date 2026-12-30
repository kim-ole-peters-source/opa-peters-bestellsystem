#!/usr/bin/env python3
"""AP08-Test Teil 2: echte Web-Anfragen gegen eine eigene Testinstanz (Produktion, Kalender, Regeln, Übernahme, Standort, Rechte, Mandanten, Handy).

Nur künstliche Daten, Testmodus (kein echter Mailversand). Eigener Port, keine Live-Seite.
Aufruf:  python3 werkzeuge/produktionstest_web.py [--fotos <Ordner>]
"""
import datetime
import hashlib
import hmac
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
import urllib.request

os.environ.setdefault("LASTTEST_PORT", "8789")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-produktion"
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
GEHEIM = "produktion-webshop-geheimnis"
ERG = []
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
HEUTE = datetime.date.today()


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{str(detail)[:300]}]" if detail and not ok else ""))


def sql(abfrage, *par):
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
    try:
        return con.execute(abfrage, par).fetchall()
    finally:
        con.close()


def sql_schreiben(abfrage, *par):
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
    con.execute(abfrage, par)
    con.commit()
    con.close()


def senden(cookie, pfad, daten, seite):
    _, text, _ = lt.ruf(seite, cookie=cookie)
    d = dict(daten)
    d["op_merkmal"] = lt.merkmal(text)
    import urllib.parse
    st, antwort, kopf = lt.ruf(pfad, urllib.parse.urlencode(d, doseq=True).encode(), cookie=cookie)
    return st, kopf.get("Location", ""), antwort


def api_auftrag(daten):
    koerper = json.dumps(daten).encode()
    sig = hmac.new(GEHEIM.encode(), koerper, hashlib.sha256).hexdigest()
    req = urllib.request.Request(lt.BASIS + "/api/webshop-bestellung", data=koerper, headers={"Content-Type": "application/json", "X-OP-Signatur": sig})
    with lt.OEFFNER.open(req, timeout=30) as a:
        return a.status


def mid(name):
    einst = json.load(open(os.path.join(DATEN, "settings.json"), encoding="utf-8"))
    for e in einst.get("time_employees", []):
        if e.get("name") == name:
            return e.get("id")
    return ""


def tag(n):
    return (HEUTE + datetime.timedelta(days=n)).isoformat()


def bestellung(nr, name, standort, abhol, posten, **extra):
    d = {"fremd_id": nr, "bestellnummer": nr, "kunde_name": name, "kunde_email": f"{nr.lower()}@example.org", "kunde_telefon": "040 5551234",
         "abholdatum": abhol, "abholzeit": "10:00", "standort": standort, "summe": 777.0, "posten": posten}
    d.update(extra)
    return api_auftrag(d)


def verlegen(cookie, nr, ort):
    """Neue Aufträge haben immer den festen Abholort; einen anderen setzt nur die Verwaltung."""
    bid = sql("SELECT id FROM kb_bestellungen WHERE bestellnummer=?", nr)[0][0]
    return senden(cookie, "/admin/auftraege/aktion", {"aktion": "standort", "id": bid, "standort": ort}, f"/admin/kundenbestellung?id={bid}")


def p(name, art, variante="", menge=1, hinweis=""):
    return {"produkt": name, "variante": variante, "menge": menge, "einzelpreis": 55.5, "gesamtpreis": 55.5 * menge, "produktart": art, "hinweis": hinweis}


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
    einst["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": False},
        {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True, "full_assortment": False},
        {"id": "produktion", "name": "Produktion", "role": "standard", "password": sich.hashen("StandortPasswortDrei"), "time_tracking_enabled": False, "full_assortment": False}]
    einst["time_employees"] = [{"name": n, "active": True, "hourly_wage": 12.5} for n in ("Anna", "Ben")]
    json.dump(einst, open(pfad, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    pr = lt.starten(HIER, DATEN, {"WEBSHOP_SECRET": GEHEIM, "OP_MAIL_KONTEN_DATEI": "", "COCKPIT_API_TOKEN": "apitoken-test"})
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT, "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
        admin = lt.cookie_von(kopf, "admin")
        sz = lt.anmelden("schwarzenbek", "StandortPasswortEins")
        bu = lt.anmelden("buechen", "StandortPasswortZwei")
        melde("W0", "Anmeldung Verwaltung und beide Standorte", admin and sz and bu)
        senden(admin, "/admin/bestellungen/pin", {"mid": mid("Anna"), "pin": "4821", "aktion": "setzen"}, "/admin/bestellungen/pins")
        senden(admin, "/admin/bestellungen/pin", {"mid": mid("Ben"), "pin": "7305", "aktion": "setzen"}, "/admin/bestellungen/pins")
        # Alle Produktionstage anschalten, damit die Testtermine unabhängig vom Wochentag des Testlaufs stabil sind ist nicht nötig:
        # wir lesen die berechneten Termine aus den Aufgaben und prüfen die Regeln gegen die Regelseite.

        print("\nW1 Aufgaben entstehen automatisch")
        ok = [bestellung("WP-6001", "Tina Torte", "Schwarzenbek", tag(12), [p("Eistorte", "torte", "Größe: Mittel · Sorten: Vanille, Schoko · Dekoration: rosa", 1, "Mit Namen Lena")]),
              bestellung("WP-6002", "Paula Praline", "Schwarzenbek", tag(10), [p("Eispralinen", "praline", "Packung: 12 Stück", 2)]),
              bestellung("WP-6003", "Viktor Vitrine", "Büchen", tag(11), [p("Eisvitrine 4", "vitrine", "Sorten: Vanille, Erdbeere · 2 Miettag(e)", 1)], rueckgabe=tag(13) + " 11:00"),
              bestellung("WP-6004", "Toni Tonne", "Büchen", tag(20), [p("Eistonne", "tonne", "Sorte: Schoko")]),
              bestellung("WP-6005", "Sara Schale", "Schwarzenbek", tag(12), [p("Eisschale 500ml", "sonstiges", "", 3)]),
              bestellung("WP-6006", "Gerda Gemischt", "Schwarzenbek", tag(14), [p("Eistorte", "torte"), p("Eisschale 500ml", "sonstiges"), p("Eispralinen", "praline")])]
        melde("W1a", "Aufträge werden angenommen", all(x == 200 for x in ok), ok)
        for nr in ("WP-6003", "WP-6004"):
            verlegen(admin, nr, "Büchen")
        bestellung("WP-6001", "Tina Torte", "Schwarzenbek", tag(12), [p("Eistorte", "torte", "Größe: Mittel · Sorten: Vanille, Schoko · Dekoration: rosa", 1, "Mit Namen Lena")])
        ids = {r[0]: r[1] for r in sql("SELECT bestellnummer, id FROM kb_bestellungen")}
        je = {nr: sorted((r[0], r[1]) for r in sql("SELECT art, typ FROM prod_aufgaben WHERE bestellung_id=?", i)) for nr, i in ids.items()}
        melde("W1b", "Torte: Herstellung + Dekoration; Praline, Vitrine, Tonne je eine Herstellung",
              je["WP-6001"] == [("torte", "dekoration"), ("torte", "herstellung")] and je["WP-6002"] == [("praline", "herstellung")]
              and je["WP-6003"] == [("vitrine", "herstellung")] and je["WP-6004"] == [("tonne", "herstellung")], je)
        melde("W1c", "Eisschale erzeugt keine Aufgabe; gemischter Auftrag nur für Torte (2) und Praline (1)", je["WP-6005"] == [] and len(je["WP-6006"]) == 3, je)
        melde("W1d", "nochmaliges Senden desselben Auftrags erzeugt keine Doppelungen", sql("SELECT COUNT(*) FROM prod_aufgaben WHERE bestellung_id=?", ids["WP-6001"])[0][0] == 2)
        tid = sql("SELECT id FROM prod_aufgaben WHERE bestellung_id=? AND typ='herstellung'", ids["WP-6001"])[0][0]

        print("\nW2 Verwaltungsseiten")
        for pf in ("/admin/produktion", f"/admin/produktion/aufgabe?id={tid}", "/admin/produktion/regeln", "/admin/produktion/uebernahme", "/admin/kalender",
                   "/admin/kalender?ansicht=tag", "/admin/kalender?ansicht=monat", "/admin/produktion?zeitraum=alle", "/admin/produktion?fehler=1", "/admin"):
            st, t, _ = lt.ruf(pf, cookie=admin)
            melde("W2a", f"lädt ohne Fehler: {pf}", st == 200 and "Traceback" not in t)
        _, t, _ = lt.ruf("/admin/produktion?ansicht=liste", cookie=admin)
        melde("W2b", "Übersicht listet alle vier Produktarten und nicht die Eisschale", all(w in t for w in ("Eistorte", "Eispralinen", "Eisvitrine 4", "Eistonne")) and "Sara Schale" not in t and "Eisschale" not in t)
        melde("W2c", "Übersicht zeigt Auftragsnummer, Kunde, Standort, Abholung", all(w in t for w in ("WP-6001", "Tina Torte", "Büchen", "10:00")))
        _, t, _ = lt.ruf("/admin/produktion?art=tonne", cookie=admin)
        melde("W2d", "Filter Produktart", "WP-6004" in t and "WP-6001" not in t)
        _, t, _ = lt.ruf("/admin/produktion?standort=B%C3%BCchen", cookie=admin)
        melde("W2e", "Filter Standort", "WP-6003" in t and "WP-6002" not in t)
        _, t, _ = lt.ruf("/admin/produktion?typ=dekoration", cookie=admin)
        melde("W2f", "Filter Aufgabenart Dekoration", "Dekoration" in t and "WP-6002" not in t and "WP-6001" in t)
        _, t, _ = lt.ruf(f"/admin/produktion/aufgabe?id={tid}", cookie=admin)
        melde("W2g", "Aufgabendetail: Größe, Sorten, Dekoration, Sonderwunsch, Abholort, Link zum Auftrag",
              all(w in t for w in ("Mittel", "Vanille, Schoko", "rosa", "Mit Namen Lena", "Schwarzenbek", f"/admin/auftrag?id={ids['WP-6001']}")))
        t_ohne = re.sub(r'value="[^"]*"', 'value=""', t)       # zufällige Sicherheitsmerkmale in versteckten Feldern können zufällig "777" enthalten
        melde("W2h", "keine Preise in Produktionsseiten", "777" not in t_ohne and "55,5" not in t_ohne and "55.5" not in t_ohne and "€" not in t_ohne, t_ohne[max(0, t_ohne.find("€") - 80):t_ohne.find("€") + 40])
        _, t, _ = lt.ruf("/admin/kalender", cookie=admin)
        melde("W2i", "Kalender: Wochenansicht Standard, Legende mit Text, Standortfilter, Terminarten", "Hintergrund = Terminart" in t and "Kundenabholung" in t and "Mietgeräterückgabe" in t and "pr-woche" in t)
        _, t, _ = lt.ruf("/admin/kalender?ansicht=monat&datum=" + tag(12), cookie=admin)
        melde("W2j", "Monatsansicht", "pr-monat" in t)
        _, t, _ = lt.ruf("/admin/kalender?ansicht=tag&datum=" + tag(12), cookie=admin)
        melde("W2k", "Tagesansicht zeigt die Termine des Tages mit Link", "WP-6001" in t and "/admin/produktion/aufgabe?id=" in t and "/admin/auftrag?id=" in t)
        _, t, _ = lt.ruf("/admin/kalender?ansicht=woche&datum=" + tag(11) + "&art=vitrine", cookie=admin)
        melde("W2l", "Kalender: Produktfilter und Rückgabe der Vitrine", "WP-6003" in t and "WP-6001" not in t)
        _, t, _ = lt.ruf("/admin/kalender?ansicht=woche&datum=" + tag(13) + "&typ=rueckgabe", cookie=admin)
        melde("W2m", "Mietgeräterückgabe erscheint im Kalender", "Mietgeräterückgabe" in t and "WP-6003" in t and "11:00" in t)
        _, t, _ = lt.ruf("/admin", cookie=admin)
        melde("W2n", "Dashboard: Produktionskarte mit Kennzahlen", all(w in t for w in ("Produktion heute", "Offene Produktionsaufgaben", "Überfällige Aufgaben", "Dekorationen heute", "Kundenabholungen heute", "Mietgeräterückgaben heute", "Fehlgeschlagene Aktualisierungen")))

        print("\nW3 Bearbeiten")
        st, ort, _ = senden(admin, "/admin/produktion/aktion", {"id": str(tid), "aktion": "status", "status": "in_arbeit"}, f"/admin/produktion/aufgabe?id={tid}")
        melde("W3a", "Status In Bearbeitung", sql("SELECT status FROM prod_aufgaben WHERE id=?", tid)[0][0] == "in_arbeit", ort)
        neu = tag(9)
        senden(admin, "/admin/produktion/aktion", {"id": str(tid), "aktion": "verschieben", "datum": neu, "grund": "Test"}, f"/admin/produktion/aufgabe?id={tid}")
        z = sql("SELECT faellig, manuell_verschoben FROM prod_aufgaben WHERE id=?", tid)[0]
        melde("W3b", "manuell verschoben und gekennzeichnet", z == (neu, 1), z)
        _, t, _ = lt.ruf("/admin/produktion?ansicht=liste", cookie=admin)
        melde("W3c", "Kennzeichen „manuell verschoben“ in der Übersicht", "manuell verschoben" in t)
        senden(admin, "/admin/produktion/aktion", {"id": str(tid), "aktion": "verschieben", "datum": "gestern", "grund": ""}, f"/admin/produktion/aufgabe?id={tid}")
        melde("W3d", "ungültiges Datum wird abgelehnt", sql("SELECT faellig FROM prod_aufgaben WHERE id=?", tid)[0][0] == neu)
        senden(admin, "/admin/produktion/aktion", {"id": str(tid), "aktion": "automatisch"}, f"/admin/produktion/aufgabe?id={tid}")
        melde("W3e", "zurück auf den berechneten Termin", sql("SELECT manuell_verschoben FROM prod_aufgaben WHERE id=?", tid)[0][0] == 0)
        v = sql("SELECT art FROM prod_verlauf WHERE aufgabe_id=? ORDER BY id", tid)
        melde("W3f", "alle Änderungen protokolliert", [x[0] for x in v] == ["angelegt", "status", "verschoben", "automatisch_zurueck"], v)
        # Auftragsänderung über die Auftragsverwaltung: Stornierung storniert Aufgaben, Zurücknahme öffnet sie
        st, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"id": str(ids["WP-6002"]), "aktion": "stornieren", "grund": "Test"}, f"/admin/kundenbestellung?id={ids['WP-6002']}")
        melde("W3g", "Stornierung des Auftrags storniert die Produktionsaufgabe",
              st in (302, 303) and "error=" not in ziel and sql("SELECT storniert FROM kb_bestellungen WHERE id=?", ids["WP-6002"])[0][0] == 1
              and sql("SELECT status FROM prod_aufgaben WHERE bestellung_id=?", ids["WP-6002"])[0][0] == "storniert", (st,ziel))
        st, ziel, _ = senden(admin, "/admin/auftraege/aktion", {"id": str(ids["WP-6002"]), "aktion": "wiederherstellen"}, f"/admin/kundenbestellung?id={ids['WP-6002']}")
        melde("W3h", "Zurücknahme öffnet sie wieder",
              st in (302, 303) and "error=" not in ziel and sql("SELECT storniert FROM kb_bestellungen WHERE id=?", ids["WP-6002"])[0][0] == 0
              and sql("SELECT status FROM prod_aufgaben WHERE bestellung_id=?", ids["WP-6002"])[0][0] == "offen", (st,ziel))


        print("\nW4 Regeln mit Vorschau")
        _, t, _ = lt.ruf("/admin/produktion/regeln", cookie=admin)
        melde("W4a", "Regelseite zeigt Wochentage, Vorlaufzeiten (3/3/3/7) und Ausnahmen", all(w in t for w in ("Montag", "Sonntag", 'name="vl_torte"', 'name="vl_tonne"')) and 'value="7"' in t)
        _, t, _ = lt.ruf("/admin/produktion/regeln?vorschau=1&pt=0&pt=1&pt=2&pt=3&pt=4&vl_torte=3&vl_praline=3&vl_vitrine=3&vl_tonne=7", cookie=admin)
        melde("W4b", "Vorschau nennt betroffene Aufgaben und ändert nichts", "Vorschau der Änderung" in t and "Speichern und Aufgaben anpassen" in t)
        vor = sql("SELECT id, faellig FROM prod_aufgaben ORDER BY id")
        _, t, _ = lt.ruf("/admin/produktion/regeln?vorschau=1&vl_torte=3", cookie=admin)
        melde("W4c", "ohne Produktionstage: verständliche Fehlermeldung", "mindestens einen Produktionstag" in t)
        _, t, _ = lt.ruf("/admin/produktion/regeln?vorschau=1&pt=0&vl_torte=x", cookie=admin)
        melde("W4d", "ungültiger Vorlauf wird abgelehnt", "Zahl zwischen 0 und 60" in t)
        senden(admin, "/admin/produktion/aktion", {"aktion": "regeln_speichern", "pt": "0,1,2,3,4,5,6", "vl_torte": "3", "vl_praline": "3", "vl_vitrine": "3", "vl_tonne": "7", "anpassen": "1"},
               "/admin/produktion/regeln")
        melde("W4e", "gespeichert: Regel gilt auch im Shop (gemeinsame Einstellung)", sql("SELECT wert FROM shop_einstellungen WHERE schluessel='produktionstage'")[0][0] == "0,1,2,3,4,5,6")
        nachher = sql("SELECT id, faellig FROM prod_aufgaben WHERE typ='herstellung' AND status!='storniert'")
        z = sql("SELECT faellig FROM prod_aufgaben WHERE bestellung_id=? AND typ='herstellung'", ids["WP-6001"])[0][0]
        melde("W4f", "alle Tage Produktionstage: Torte genau 3 Tage vor Abholung", z == tag(9), z)
        senden(admin, "/admin/produktion/aktion", {"aktion": "ausnahme_neu", "datum": tag(9), "typ": "frei", "art": "", "grund": "Betriebsausflug"}, "/admin/produktion/regeln")
        z = sql("SELECT faellig FROM prod_aufgaben WHERE bestellung_id=? AND typ='herstellung'", ids["WP-6001"])[0][0]
        melde("W4g", "produktionsfreier Tag: Aufgabe rückt auf den Vortag", z == tag(8), z)
        _, t, _ = lt.ruf("/admin/produktion/regeln", cookie=admin)
        melde("W4h", "Ausnahme in der Liste mit Grund", "Betriebsausflug" in t and "produktionsfrei" in t)
        _, t, _ = lt.ruf("/admin/shop/regeln", cookie=admin)
        melde("W4i", "Shop-Regelseite verweist auf die gemeinsame Stelle (keine zweite Pflege)", "/admin/produktion/regeln" in t)
        ausn = sql("SELECT id FROM shop_produktionsausnahmen")[0][0]
        senden(admin, "/admin/produktion/aktion", {"aktion": "ausnahme_loeschen", "ausnahme_id": str(ausn)}, "/admin/produktion/regeln")
        z = sql("SELECT faellig FROM prod_aufgaben WHERE bestellung_id=? AND typ='herstellung'", ids["WP-6001"])[0][0]
        melde("W4j", "Ausnahme entfernt: Aufgabe zurück auf Tag -9", z == tag(9), z)
        senden(admin, "/admin/produktion/aktion", {"aktion": "regeln_speichern", "pt": "0,1,3,4", "vl_torte": "3", "vl_praline": "3", "vl_vitrine": "3", "vl_tonne": "7", "anpassen": "1"}, "/admin/produktion/regeln")

        print("\nW5 Übernahme vorhandener Aufträge")
        sql_schreiben("UPDATE prod_meta SET wert='2099-01-01 00:00:00' WHERE schluessel='automatik_ab'")
        bestellung("WP-7001", "Alt Anna", "Schwarzenbek", tag(15), [p("Eistorte", "torte")])
        bestellung("WP-7002", "Alt Bernd", "Büchen", tag(15), [p("Etwas Besonderes", "")])
        bestellung("WP-7003", "Alt Clara", "Büchen", tag(-5), [p("Eistorte", "torte")])
        i7 = {r[0]: r[1] for r in sql("SELECT bestellnummer, id FROM kb_bestellungen WHERE bestellnummer LIKE 'WP-70%'")}
        melde("W5a", "ältere Aufträge erzeugen keine Aufgaben von selbst", not sql("SELECT 1 FROM prod_aufgaben WHERE bestellung_id IN (?,?,?)", *i7.values()))
        _, t, _ = lt.ruf("/admin/produktion/uebernahme", cookie=admin)
        melde("W5b", "Vorschau: erkannte Aufträge, Aufgaben, fehlende Produktdaten; vergangener Auftrag nicht dabei", "WP-7001" in t and "WP-7002" in t and "WP-7003" not in t and "nicht erkennbar" in t and "Zuordnen" in t)
        senden(admin, "/admin/produktion/aktion", {"aktion": "uebernehmen", "auftrag": [str(i7["WP-7001"])]}, "/admin/produktion/uebernahme")
        senden(admin, "/admin/produktion/aktion", {"aktion": "uebernehmen", "auftrag": [str(i7["WP-7001"])]}, "/admin/produktion/uebernahme")
        melde("W5c", "Übernahme wiederholbar ohne Doppelungen; nicht gewählte bleiben ohne Aufgaben", sql("SELECT COUNT(*) FROM prod_aufgaben WHERE bestellung_id=?", i7["WP-7001"])[0][0] == 2
              and not sql("SELECT 1 FROM prod_aufgaben WHERE bestellung_id=?", i7["WP-7002"]))
        pid = sql("SELECT id FROM kb_posten WHERE bestellung_id=?", i7["WP-7002"])[0][0]
        senden(admin, "/admin/produktion/aktion", {"aktion": "produktart", "posten_id": str(pid), "art": "tonne"}, "/admin/produktion/uebernahme")
        melde("W5d", "manuelle Zuordnung eines unklaren Postens", sql("SELECT produktart FROM kb_posten WHERE id=?", pid)[0][0] == "tonne")
        sql_schreiben("UPDATE prod_meta SET wert='2000-01-01 00:00:00' WHERE schluessel='automatik_ab'")

        print("\nW6 Standort: Sicht, PIN, Schutz")
        _, t, _ = lt.ruf("/standort/produktion?zeitraum=alle", cookie=sz)
        melde("W6a", "Schwarzenbek sieht nur eigene Aufgaben", "WP-6001" in t and "WP-6002" in t and "WP-6003" not in t and "WP-6004" not in t)
        melde("W6b", "Standort: keine Preise, keine E-Mail, keine Telefonnummer", all(w not in t for w in ("777", "55,5", "55.5", "example.org", "5551234", "€")))
        _, t_bu, _ = lt.ruf("/standort/produktion?zeitraum=alle", cookie=bu)
        melde("W6c", "Büchen sieht nur eigene Aufgaben", "WP-6003" in t_bu and "WP-6001" not in t_bu)
        st, _, _ = lt.ruf("/standort/produktion", cookie="")
        melde("W6d", "ohne Standortanmeldung kein Zugriff", st in (302, 303))
        t2 = sql("SELECT id FROM prod_aufgaben WHERE bestellung_id=? AND typ='herstellung'", ids["WP-6002"])[0][0]
        senden(sz, "/standort/produktion/aktion", {"id": str(t2), "status": "fertig", "pin": "0000", "zeitraum": "alle"}, "/standort/produktion?zeitraum=alle")
        melde("W6e", "falsche PIN: Aufgabe bleibt offen", sql("SELECT status FROM prod_aufgaben WHERE id=?", t2)[0][0] == "offen")
        tb = sql("SELECT id FROM prod_aufgaben WHERE bestellung_id=?", ids["WP-6003"])[0][0]
        senden(sz, "/standort/produktion/aktion", {"id": str(tb), "status": "fertig", "pin": "7305", "zeitraum": "alle"}, "/standort/produktion?zeitraum=alle")
        melde("W6f", "fremde Standortaufgabe lässt sich nicht abschließen (auch nicht mit gültiger PIN)", sql("SELECT status FROM prod_aufgaben WHERE id=?", tb)[0][0] == "offen")
        senden(sz, "/standort/produktion/aktion", {"id": str(t2), "status": "fertig", "pin": "7305", "zeitraum": "alle"}, "/standort/produktion?zeitraum=alle")
        z = sql("SELECT status, erledigt_von, erledigt_von_id, erledigt_standort, erledigt_am FROM prod_aufgaben WHERE id=?", t2)[0]
        melde("W6g", "richtige PIN: Name, dauerhafte Kennung, Standort und Zeit gespeichert", z[0] == "fertig" and z[1] == "Ben" and z[2] == mid("Ben") and z[3] == "Schwarzenbek" and z[4], z)
        senden(sz, "/standort/produktion/aktion", {"id": str(t2), "status": "offen", "pin": "7305", "zeitraum": "alle"}, "/standort/produktion?zeitraum=alle")
        melde("W6h", "abgeschlossene Aufgabe kann der Standort nicht wieder öffnen", sql("SELECT status FROM prod_aufgaben WHERE id=?", t2)[0][0] == "fertig")
        senden(sz, "/standort/produktion/aktion", {"id": str(t2), "status": "storniert", "pin": "7305", "zeitraum": "alle"}, "/standort/produktion?zeitraum=alle")
        melde("W6i", "Standort kann nicht stornieren", sql("SELECT status FROM prod_aufgaben WHERE id=?", t2)[0][0] == "fertig")
        _, t, _ = lt.ruf(f"/admin/produktion/aufgabe?id={t2}", cookie=admin)
        melde("W6j", "Verwaltung sieht Mitarbeiter-ID, Zeit und Standort", "Ben" in t and mid("Ben") in t and "Schwarzenbek" in t)
        # Änderung nach Fertigstellung: übernommen, nur Hinweistext
        sql_schreiben("UPDATE kb_bestellungen SET sync_geschuetzt=0 WHERE id=?", ids["WP-6002"])
        bestellung("WP-6002", "Paula Praline", "Schwarzenbek", tag(16), [p("Eispralinen", "praline", "Packung: 12 Stück", 5)])
        z = sql("SELECT status, konflikt FROM prod_aufgaben WHERE id=?", t2)[0]
        melde("W6k", "Änderung nach Fertigstellung: bleibt fertig, Hinweistext ohne Bestätigung", z[0] == "fertig" and z[1].startswith("Nach Fertigstellung geändert: "), z)
        _, ta, _ = lt.ruf(f"/admin/produktion/aufgabe?id={t2}", cookie=admin)
        _, tl, _ = lt.ruf("/admin/produktion?status=fertig", cookie=admin)
        _, td, _ = lt.ruf("/admin", cookie=admin)
        _, t, _ = lt.ruf("/admin/produktion?status=konflikt", cookie=admin)
        melde("W6l", "Nirgends „Konflikt“ oder „Als geprüft vermerken“; alter Verweis zeigt die offenen Aufgaben", "Nach Fertigstellung geändert" in ta and "Nach Fertigstellung geändert" in tl and not any(w in x for x in (t.replace("status=konflikt", ""), ta, tl, td) for w in ("Konflikt", "konflikt", "geprüft vermerken")) and "Aufgabe" in t, [(i, x[max(0, x.lower().find("konflikt") - 60):][:120]) for i, x in enumerate((t, ta, tl, td)) if "konflikt" in x.lower()])

        print("\nW7 Rechte und Mandanten")
        for mail_, rolle_ in (("prod@example.invalid", "produktion"), ("service@example.invalid", "service")):
            con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
            con_.execute("INSERT INTO sich_benutzer (email, name, passwort, erstellt, muss_passwort_wechseln) VALUES (?,?,?,?,0)", (mail_, rolle_, sich.hashen(PASSWORT), "2026-12-12 08:00:00"))
            nid_ = con_.execute("SELECT last_insert_rowid()").fetchone()[0]
            con_.execute("INSERT INTO sich_benutzer_rollen (benutzer_id, unternehmen_id, rolle) VALUES (?,1,?)", (nid_, rolle_))
            con_.commit(); con_.close()
        ck = {}
        for mail_ in ("prod@example.invalid", "service@example.invalid"):
            _, t_, _ = lt.ruf("/admin/login")
            _, _, kopf_ = lt.ruf("/admin/login", {"email": mail_, "passwort": PASSWORT, "op_merkmal": lt.merkmal(t_)})
            ck[mail_] = lt.cookie_von(kopf_, "admin")
        for pf in ("/admin/produktion", f"/admin/produktion/aufgabe?id={tid}", "/admin/produktion/regeln", "/admin/produktion/uebernahme", "/admin/kalender"):
            st_, t_, _ = lt.ruf(pf, cookie=ck["service@example.invalid"])
            melde("W7a", f"ohne Recht gesperrt (403, kein Inhalt): {pf}", st_ == 403 and "Tina" not in t_ and "WP-6001" not in t_)
            st_, t_, _ = lt.ruf(pf, cookie=ck["prod@example.invalid"])
            melde("W7b", f"Rolle Produktion erreicht: {pf}", st_ == 200 and "Traceback" not in t_)
        _, t_, _ = lt.ruf("/admin/produktion", cookie=ck["prod@example.invalid"])
        melde("W7c", "Produktionsrolle sieht keine Preise und keine Kontaktdaten", all(w not in t_ for w in ("777", "55,5", "example.org", "5551234")))
        st_, _, _ = senden(ck["service@example.invalid"], "/admin/produktion/aktion", {"id": str(tid), "aktion": "status", "status": "fertig"}, "/admin")
        melde("W7d", "Aktion ohne Recht bewirkt nichts", sql("SELECT status FROM prod_aufgaben WHERE id=?", tid)[0][0] != "fertig")
        r_ = senden(ck["prod@example.invalid"], "/admin/produktion/aktion", {"id": str(tid), "aktion": "status", "status": "fertig"}, f"/admin/produktion/aufgabe?id={tid}")
        print("   (Produktionsrolle:", r_[0], r_[1], ")")
        melde("W7e", "Produktionsrolle darf Aufgaben bearbeiten", sql("SELECT status FROM prod_aufgaben WHERE id=?", tid)[0][0] == "fertig")
        senden(admin, "/admin/produktion/aktion", {"id": str(tid), "aktion": "status", "status": "offen"}, f"/admin/produktion/aufgabe?id={tid}")
        # Fremdes Unternehmen
        sql_schreiben("UPDATE prod_aufgaben SET unternehmen_id=2 WHERE bestellung_id=?", ids["WP-6004"])
        sql_schreiben("UPDATE kb_bestellungen SET unternehmen_id=2 WHERE id=?", ids["WP-6004"])
        fremd = sql("SELECT id FROM prod_aufgaben WHERE bestellung_id=?", ids["WP-6004"])[0][0]
        _, t_, _ = lt.ruf("/admin/produktion?ansicht=liste", cookie=admin)
        melde("W7f", "Aufgabe eines anderen Unternehmens fehlt in der Übersicht", "WP-6004" not in t_ and "Toni" not in t_)
        _, t_, _ = lt.ruf(f"/admin/produktion/aufgabe?id={fremd}", cookie=admin)
        melde("W7g", "Direktaufruf zeigt nichts", "Toni" not in t_ and "gibt es nicht" in t_)
        _, t_, _ = lt.ruf("/admin/kalender?ansicht=monat&datum=" + tag(20), cookie=admin)
        melde("W7h", "Kalender zeigt fremde Termine nicht", "WP-6004" not in t_ and "Toni" not in t_)
        senden(admin, "/admin/produktion/aktion", {"id": str(fremd), "aktion": "status", "status": "fertig"}, "/admin/produktion")
        senden(admin, "/admin/produktion/aktion", {"id": str(fremd), "aktion": "verschieben", "datum": tag(30)}, "/admin/produktion")
        melde("W7i", "fremde Aufgabe lässt sich weder abschließen noch verschieben", sql("SELECT status, faellig FROM prod_aufgaben WHERE id=?", fremd)[0][0] == "offen" and sql("SELECT faellig FROM prod_aufgaben WHERE id=?", fremd)[0][0] != tag(30))
        sql_schreiben("UPDATE prod_aufgaben SET unternehmen_id=1 WHERE bestellung_id=?", ids["WP-6004"])
        sql_schreiben("UPDATE kb_bestellungen SET unternehmen_id=1 WHERE id=?", ids["WP-6004"])


        print("\nW7x Produktionsrolle: keine Links, die in einer Fehlermeldung enden; eingeschränkte Ansicht")
        pk = ck["prod@example.invalid"]
        _, t_, _ = lt.ruf(f"/admin/produktion/aufgabe?id={tid}", cookie=pk)
        melde("W7j", "Aufgabe: kein Link auf den gesperrten Auftrag, stattdessen Produktionsansicht; kein Kundenname",
              "/admin/auftrag?id=" not in t_ and f"/admin/produktion/auftrag?id={ids['WP-6001']}" in t_ and "Tina" not in t_)
        st_, t_, _ = lt.ruf(f"/admin/produktion/auftrag?id={ids['WP-6001']}", cookie=pk)
        t_o = re.sub(r'value="[^"]*"', 'value=""', t_)
        melde("W7k", "Produktionsansicht: 200, Produkt und Angaben vorhanden, ohne Namen, Kontakt, Preise, ohne Link zum vollen Auftrag",
              st_ == 200 and "Mittel" in t_ and "Vanille, Schoko" in t_ and "Mit Namen Lena" in t_ and all(w not in t_o for w in ("Tina", "example.org", "5551234", "777", "55,5", "€"))
              and "/admin/auftrag?id=" not in t_)
        alle_links = set()
        for pf in ("/admin/produktion", "/admin/produktion/rueckgaben", "/admin/kalender?ansicht=monat&datum=" + tag(18), "/admin/kalender?ansicht=woche&datum=" + tag(18), "/admin/produktion/uebernahme", "/admin/produktion?fehler=1"):
            _, t_, _ = lt.ruf(pf, cookie=pk)
            alle_links |= set(re.findall(r'href="(/admin/[^"#]*)"', t_))
        gesperrt = []
        for l_ in sorted(alle_links)[:80]:
            if l_.startswith(("/admin/logout", "/admin/produktion/aktion")):
                continue
            st_, _, _ = lt.ruf(l_.replace("&amp;", "&"), cookie=pk)
            if st_ in (403, 404, 500):
                gesperrt.append((l_, st_))
        melde("W7l", f"Alle {len(alle_links)} Links der Produktionsseiten sind für die Produktionsrolle erreichbar", not gesperrt, gesperrt[:5])
        _, t_, _ = lt.ruf(f"/admin/produktion/aufgabe?id={tid}", cookie=admin)
        melde("W7m", "Verwaltung mit Auftragsrecht sieht weiter den Link zum vollen Auftrag und den Kunden", f"/admin/auftrag?id={ids['WP-6001']}" in t_ and "Tina" in t_)
        st_, t_, _ = lt.ruf(f"/admin/produktion/auftrag?id={ids['WP-6001']}", cookie=ck["service@example.invalid"])
        melde("W7n", "Ohne Recht ist auch die Produktionsansicht gesperrt", st_ == 403 and "Mittel" not in t_)
        sql_schreiben("UPDATE kb_bestellungen SET unternehmen_id=2 WHERE id=?", ids["WP-6004"])
        st_, t_, _ = lt.ruf(f"/admin/produktion/auftrag?id={ids['WP-6004']}", cookie=admin)
        sql_schreiben("UPDATE kb_bestellungen SET unternehmen_id=1 WHERE id=?", ids["WP-6004"])
        melde("W7o", "Produktionsansicht eines Auftrags eines anderen Unternehmens: nichts", "Toni" not in t_ and "gibt es nicht" in t_)

        print("\nW7y Manuelle Aufgaben, alter Plan, Rückgaben")
        senden(admin, "/admin/produktion/aktion", {"aktion": "manuell_anlegen", "art": "torte", "datum": tag(17), "kunde": "Familie Beispiel", "was": "Geburtstagstorte", "notiz": "ohne Nüsse", "standort": "Schwarzenbek"}, "/admin/produktion/neu")
        z_ = sql("SELECT id, art, faellig, standort FROM prod_aufgaben WHERE bestellung_id=0 ORDER BY id DESC LIMIT 1")
        melde("W7p", "Manuelle Aufgabe über die Seite angelegt", bool(z_) and z_[0][1] == "torte" and z_[0][2] == tag(17) and z_[0][3] == "Schwarzenbek", z_)
        st_, t_, _ = lt.ruf(f"/admin/produktion/aufgabe?id={z_[0][0]}", cookie=pk)
        melde("W7q", "Produktionsrolle sieht die manuelle Aufgabe mit Inhalt und Notiz", st_ == 200 and "Geburtstagstorte" in t_ and "ohne Nüsse" in t_)
        senden(admin, "/admin/produktion/aktion", {"aktion": "manuell_aendern", "id": str(z_[0][0]), "art": "vitrine", "datum": tag(18), "kunde": "Familie Beispiel", "was": "Geburtstagstorte", "notiz": "ohne Nüsse", "standort": "Schwarzenbek"}, f"/admin/produktion/neu?id={z_[0][0]}")
        melde("W7r", "Ändern über die Seite", sql("SELECT art, faellig FROM prod_aufgaben WHERE id=?", z_[0][0])[0] == ("vitrine", tag(18)))
        # alter Plan über die Schnittstelle anlegen, dann übernehmen
        import urllib.request
        def api(d):
            rq = urllib.request.Request(lt.BASIS + "/api/production-job", data=json.dumps(d).encode(), headers={"X-API-Key": "apitoken-test", "Content-Type": "application/json"})
            try:
                return json.loads(urllib.request.urlopen(rq, timeout=10).read().decode())
            except Exception as ex:
                return {"ok": False, "fehler": repr(ex)}
        a1 = api({"section": "eistorten", "customer_name": "Altkunde Eins", "order_text": "Torte Mokka", "due_date": tag(19), "note": "alt-1", "location": "produktion"})
        a2 = api({"section": "backen", "customer_name": "Altkunde Zwei", "order_text": "Waffeln", "due_date": tag(20), "note": "alt-2", "location": "produktion"})
        melde("W7s", "Altaufträge über die bisherige Schnittstelle angelegt", a1.get("ok") and a2.get("ok"), (a1, a2))
        st_, t_, _ = lt.ruf("/admin/produktion/uebernahme", cookie=admin)
        melde("W7t", "Übernahmeseite zeigt die Altaufträge als Vorschau, noch nichts übernommen", "Altkunde Eins" in t_ and "Altkunde Zwei" in t_ and not sql("SELECT 1 FROM prod_aufgaben WHERE schluessel LIKE 'alt:%'"))
        _, t_c, _ = lt.ruf("/cockpit", cookie=admin)
        senden(admin, "/admin/produktion/aktion", {"aktion": "alt_alle"}, "/admin/produktion/uebernahme")
        senden(admin, "/admin/produktion/aktion", {"aktion": "alt_alle"}, "/admin/produktion/uebernahme")
        n_alt = sql("SELECT COUNT(*) FROM prod_aufgaben WHERE schluessel LIKE 'alt:%'")[0][0]
        melde("W7u", "Übernahme (zweimal ausgelöst): genau zwei Aufgaben, keine Doppelungen", n_alt == 2, n_alt)
        st_, t_, _ = lt.ruf("/admin/produktion?ansicht=liste", cookie=admin)
        melde("W7v", "Neue Übersicht zeigt die übernommenen Aufträge", "Altkunde Eins" in t_ and "Altkunde Zwei" in t_ and "aus dem alten Plan" in t_)
        _, t_, _ = lt.ruf("/admin/produktion?art=backen", cookie=admin)
        melde("W7w", "Filter Backen", "Altkunde Zwei" in t_ and "Altkunde Eins" not in t_)
        a3 = api({"section": "eistorten", "customer_name": "Altkunde Drei", "order_text": "Torte", "due_date": tag(21), "location": "produktion"})
        melde("W7x", "Automatik aus: neuer Eintrag über die Schnittstelle wird nicht automatisch übernommen", a3.get("ok") and n_alt == sql("SELECT COUNT(*) FROM prod_aufgaben WHERE schluessel LIKE 'alt:%'")[0][0])
        senden(admin, "/admin/produktion/aktion", {"aktion": "alt_laufend", "an": "1"}, "/admin/produktion/uebernahme")
        a4 = api({"section": "eistorten", "customer_name": "Altkunde Vier", "order_text": "Torte", "due_date": tag(22), "location": "produktion"})
        melde("W7y", "Automatik an: neuer Eintrag über die Schnittstelle erscheint in der neuen Übersicht (und der noch offene Drei auch)",
              a4.get("ok") and sql("SELECT COUNT(*) FROM prod_aufgaben WHERE schluessel LIKE 'alt:%'")[0][0] == 4)
        st_, t_, _ = lt.ruf("/cockpit", cookie=sz)
        melde("W7z", "Das Standort-Cockpit läuft weiter (200)", st_ == 200 and "Traceback" not in t_, st_)
        # Rückgabe
        st_, t_, _ = lt.ruf("/admin/produktion/rueckgaben", cookie=pk)
        melde("W7aa", "Rückgabenseite erreichbar, mit Erklärung", st_ == 200 and "Buchung" in t_)
        r_best = sql("SELECT bestellnummer, rueckgabe FROM kb_bestellungen WHERE rueckgabe IS NOT NULL AND rueckgabe!='' AND unternehmen_id=1 LIMIT 1")
        if r_best:
            bn_ = r_best[0][0]
            senden(pk, "/admin/produktion/aktion", {"aktion": "rueckgabe", "bestellnummer": bn_, "geraet": "", "soll": r_best[0][1], "notiz": "ok"}, "/admin/produktion/rueckgaben")
            melde("W7ab", "Rückgabe erfassen (Produktionsrolle)", sql("SELECT COUNT(*) FROM prod_rueckgaben WHERE bestellnummer=? AND storniert_am IS NULL", bn_)[0][0] == 1)
            senden(pk, "/admin/produktion/aktion", {"aktion": "rueckgabe", "bestellnummer": bn_, "geraet": "", "soll": r_best[0][1]}, "/admin/produktion/rueckgaben")
            melde("W7ac", "Zweite Erfassung wird abgelehnt", sql("SELECT COUNT(*) FROM prod_rueckgaben WHERE bestellnummer=? AND storniert_am IS NULL", bn_)[0][0] == 1)
        else:
            melde("W7ab", "Rückgabe erfassen", False, "kein Auftrag mit Rückgabe im Testbestand")

        print("\nW8 Fehlgeschlagene Aktualisierung sichtbar")
        sql_schreiben("INSERT OR REPLACE INTO auf_aktualisierung (bestell_id, unternehmen_id, grund, version, status, versuche, letzter_fehler, angefordert_am, naechster_versuch) VALUES (?,1,'test',1,'offen',3,'Test-Fehler',datetime('now'),'2099-01-01 00:00:00')", ids["WP-6003"])
        _, t_, _ = lt.ruf("/admin/produktion?fehler=1", cookie=admin)
        melde("W8a", "Fehlerliste zeigt den Auftrag und den Fehler", "WP-6003" in t_ or str(ids["WP-6003"]) in t_ and "Test-Fehler" in t_)
        _, t_, _ = lt.ruf("/admin", cookie=admin)
        melde("W8b", "Dashboard weist auf den Fehler hin", re.search(r">1</b> Fehlgeschlagene Aktualisierungen", t_) is not None)
        senden(admin, "/admin/produktion/aktion", {"aktion": "fehler_wiederholen"}, "/admin/produktion?fehler=1")
        melde("W8c", "Wiederholung schließt den Fehler", not sql("SELECT 1 FROM auf_aktualisierung WHERE status='offen' AND letzter_fehler IS NOT NULL"))

        print("\nW10 Wochenplan")
        mo = HEUTE - datetime.timedelta(days=HEUTE.weekday())
        iso = lambda n: (HEUTE + datetime.timedelta(days=n)).isoformat()  # noqa: E731
        beispiele(mo)
        wid = {k: sql("SELECT id FROM prod_aufgaben WHERE schluessel=?", "wp:" + k)[0][0] for k in ("spaet", "heute", "fertig", "naechste", "fremd", "buechen", "weg", "gestern_fertig")}
        def karte(text, i):
            m = re.search(rf'<(?:article|details)[^>]*id="aufgabe-{i}".*?</(?:article|details)>', text, re.S)
            return m.group(0) if m else ""
        def spalte_heute(text):
            m = re.search(r'<section class="pw-tag pw-heute">.*?</section>', text, re.S)
            return m.group(0) if m else ""
        def weiter(antwort):        # Weiterleitung ohne Sprungziel öffnen
            return lt.ruf(antwort[1].split("#")[0], cookie=admin)[1]
        _, t, _ = lt.ruf("/admin/produktion", cookie=admin)
        h_ = spalte_heute(t)
        melde("W10a", "Startseite ist der Wochenplan: sieben Tage, ohne Filterformular und Kennzahlen", t.count('class="pw-tag') + t.count('class="pw-schmal') == 7 and "vw-filter" not in t and "pr-kacheln" not in t)
        melde("W10b", "Überfällige Aufgabe steht bei heute, mit Hinweis", "Seit gestern offen" in karte(h_, wid["spaet"]), h_[:200])
        melde("W10c", "Aufgabe von heute mit Größe und Kunde", "Eistorte 26 cm" in karte(h_, wid["heute"]) and "Familie Krüger" in karte(h_, wid["heute"]))
        melde("W10d", "Fertige Aufgabe bleibt durchgestrichen mit „Doch nicht fertig“", "pw-fertig" in karte(h_, wid["fertig"]) and "Doch nicht fertig" in karte(h_, wid["fertig"]))
        melde("W10e", "Stornierte und fremde Aufgaben sowie die nächste Woche fehlen", not karte(t, wid["weg"]) and not karte(t, wid["fremd"]) and "Fremdfirma" not in t and not karte(t, wid["naechste"]))
        r_ = senden(admin, "/admin/produktion/aktion", {"aktion": "status", "id": wid["spaet"], "status": "fertig", "woche": mo.isoformat()}, "/admin/produktion")
        t = weiter(r_)
        melde("W10f", "„Fertig“ speichert und führt zurück in die Woche", sql("SELECT status FROM prod_aufgaben WHERE id=?", wid["spaet"])[0][0] == "fertig" and r_[1].startswith(f"/admin/produktion?tag={mo.isoformat()}") and r_[1].endswith(f"#aufgabe-{wid['spaet']}"), r_[:2])
        melde("W10g", "Heute nachgeholte Aufgabe bleibt bei heute sichtbar", "pw-fertig" in karte(spalte_heute(t), wid["spaet"]))
        r_ = senden(admin, "/admin/produktion/aktion", {"aktion": "status", "id": wid["spaet"], "status": "offen", "woche": mo.isoformat()}, "/admin/produktion")
        melde("W10h", "„Doch nicht fertig“ öffnet wieder", sql("SELECT status, erledigt_am FROM prod_aufgaben WHERE id=?", wid["spaet"])[0] == ("offen", None))
        r_ = senden(admin, "/admin/produktion/aktion", {"aktion": "status", "id": wid["heute"], "status": "offen", "woche": "https://boese.example"}, "/admin/produktion")
        melde("W10i", "Ungültige Wochenangabe führt nie nach außen", r_[1].startswith("/admin/produktion"), r_[1])
        _, t, _ = lt.ruf(f"/admin/produktion?tag={iso(7)}", cookie=admin)
        melde("W10j", "Nächste Woche: eigene Aufgaben, keine überfälligen, Knopf „Diese Woche“", bool(karte(t, wid["naechste"])) and not karte(t, wid["spaet"]) and "Diese Woche" in t)
        _, t, _ = lt.ruf("/admin/produktion?tag=unsinn", cookie=admin)
        melde("W10k", "Unsinnige Angabe zeigt die laufende Woche", bool(spalte_heute(t)))
        st_, t, _ = lt.ruf("/admin/produktion/mehr", cookie=admin)
        melde("W10l", "„Mehr“ führt zu allen übrigen Funktionen", st_ == 200 and all(x in t for x in ("/admin/produktion/neu", "ansicht=liste", "status=fertig", "/admin/kalender", "/admin/produktion/rueckgaben", "/admin/produktion/regeln", "/admin/produktion/uebernahme")))
        for l_ in set(re.findall(r'<a href="(/admin/[^"]*)"><span><b>', t)):
            melde("W10m", f"Erreichbar für die Produktionsrolle: {l_}", lt.ruf(l_.replace("&amp;", "&"), cookie=pk)[0] == 200)
        for pf in ("/admin/produktion", "/admin/produktion?ansicht=liste"):
            _, t, _ = lt.ruf(pf, cookie=pk)
            melde("W10n", f"Produktionsrolle sieht Aufgaben, aber keine Kundennamen: {pf}", bool(re.search("Eistorte", t)) and "Familie Krüger" not in t and "Tina" not in t)
        for pf in ("/admin/produktion", "/admin/produktion/mehr"):
            st_, t, _ = lt.ruf(pf, cookie=ck["service@example.invalid"])
            melde("W10o", f"Ohne Recht gesperrt: {pf}", st_ == 403 and "Krüger" not in t)
        _, t, _ = lt.ruf(f"/admin/produktion/aufgabe?id={wid['heute']}", cookie=admin)
        m = re.search(r'name="datum" value="([0-9-]+)"><button class="button">Auf ', t)
        melde("W10p", "Aufgabe bietet den nächsten Produktionstag an", bool(m) and m.group(1) > HEUTE.isoformat(), m and m.group(1))
        # Standort
        _, t, _ = lt.ruf("/standort/produktion", cookie=sz)
        melde("W10q", "Standort: Wochenplan mit eigenen Aufgaben, ohne Kundennamen, ohne fremden Standort", bool(karte(t, wid["heute"])) and not karte(t, wid["buechen"]) and "Krüger" not in t and "Fremdfirma" not in t)
        r_ = senden(sz, "/standort/produktion/aktion", {"id": wid["heute"], "status": "fertig", "pin": "0000", "woche": mo.isoformat()}, "/standort/produktion")
        melde("W10r", "Standort: falsche PIN ändert nichts, Karte bleibt offen", sql("SELECT status FROM prod_aufgaben WHERE id=?", wid["heute"])[0][0] == "offen" and f"offen={wid['heute']}" in r_[1] and "error=" in r_[1], r_[1])
        r_ = senden(sz, "/standort/produktion/aktion", {"id": wid["heute"], "status": "fertig", "woche": mo.isoformat()}, "/standort/produktion")
        melde("W10s", "Standort: ohne PIN geht nichts", sql("SELECT status FROM prod_aufgaben WHERE id=?", wid["heute"])[0][0] == "offen")
        r_ = senden(sz, "/standort/produktion/aktion", {"id": wid["heute"], "status": "fertig", "pin": "7305", "woche": mo.isoformat()}, "/standort/produktion")
        _, t, _ = lt.ruf("/standort/produktion", cookie=sz)
        melde("W10t", "Standort: mit PIN fertig, Name steht dabei, kein Zurücknehmen am Standort", sql("SELECT status, erledigt_von FROM prod_aufgaben WHERE id=?", wid["heute"])[0] == ("fertig", "Ben") and "Fertig gemeldet von Ben" in karte(t, wid["heute"]) and "<form" not in karte(t, wid["heute"]), r_[1])
        senden(admin, "/admin/produktion/aktion", {"aktion": "status", "id": wid["heute"], "status": "offen", "woche": mo.isoformat()}, "/admin/produktion")

        print("\nW9 Alte Seiten unverändert")
        for pf in ("/admin/kundenbestellungen", "/admin/kundenbestellungen/kalender", "/admin/auftraege", "/admin/orders", "/admin/shop", "/admin/shop/regeln", "/admin/aufgaben", "/admin/personal/zeiten"):
            melde("W9", f"läuft weiter: {pf}", lt.ruf(pf, cookie=admin)[0] == 200)
        st, _, kopf = lt.ruf("/admin/offene-punkte", cookie=admin)
        melde("W9a-umleitung", "Alte Vorgangsliste leitet auf die Bestellungen um", st in (301,302,303,307) and kopf.get("Location", "").startswith("/admin/kundenbestellungen"))
        melde("W9b", "alte Zeitseite /admin/time führt auf die neue Personalverwaltung (AP11)", lt.ruf("/admin/time", cookie=admin)[0] in (301, 302, 303, 307))
        if FOTOS:
            browser(FOTOS, admin, sz, tid, ids)
    finally:
        pr.send_signal(signal.SIGTERM)
        try:
            pr.wait(timeout=20)
        except Exception:
            pr.kill()
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    return 0 if all(ERG) else 1


def beispiele(mo):
    """Künstliche Aufgaben rund um heute für den Wochenplan."""
    def neu(k, versatz, art, typ, produkt, groesse, kunde, menge=1, status="offen", u=1, ort="Schwarzenbek", zeit="", erledigt=None):
        tag_ = (HEUTE + datetime.timedelta(days=versatz)).isoformat()
        d = {"bestellnummer": "WP-W" + k, "kunde": kunde, "produkt": produkt, "menge": menge, "gruppen": [["Größe", groesse], ["Sorten", "Erdbeere, Joghurt"]] if groesse else [],
             "abholdatum": (HEUTE + datetime.timedelta(days=versatz + (0 if typ == "dekoration" else 14))).isoformat(), "abholzeit": zeit, "standort": ort, "sonderwunsch": "Aufschrift „Alles Gute“" if typ == "dekoration" else ""}
        sql_schreiben("INSERT INTO prod_aufgaben (unternehmen_id, bestellung_id, schluessel, art, typ, faellig, auto_faellig, status, details, standort, erstellt_am, geaendert_am, erledigt_am, erledigt_von) VALUES (?,999001,?,?,?,?,?,?,?,?,?,?,?,?)",
                      u, "wp:" + k, art, typ, tag_, tag_, status, json.dumps(d, ensure_ascii=False), ort, "2026-12-01 08:00:00", "2026-12-01 08:00:00", erledigt, "Ben" if erledigt else None)
    jetzt_ = HEUTE.isoformat() + " 08:15:00"
    neu("deko", 0, "torte", "dekoration", "Eistorte", "20 cm", "Familie Müller", zeit="14:00")
    neu("spaet", -1, "torte", "herstellung", "Eistorte", "20 cm", "Familie Vogt")
    neu("heute", 0, "torte", "herstellung", "Eistorte", "26 cm", "Familie Krüger")
    neu("fertig", 0, "praline", "herstellung", "Eispralinen", "24 Stück", "Frau Schneider", status="fertig", erledigt=jetzt_)
    neu("gestern_fertig", -1, "praline", "herstellung", "Eispralinen", "12 Stück", "Herr Ohl", status="fertig", erledigt=(HEUTE - datetime.timedelta(days=1)).isoformat() + " 09:00:00")
    neu("arbeit", 0, "praline", "herstellung", "Eispralinen", "48 Stück", "Herr Brandt", menge=2, status="in_arbeit")
    neu("weg", 0, "torte", "herstellung", "Eistorte", "20 cm", "Storno Person", status="storniert")
    neu("buechen", 0, "vitrine", "herstellung", "Mobile Eisvitrine", "4 Sorten", "Herr Weber", ort="Büchen")
    neu("fremd", 0, "torte", "herstellung", "Eistorte", "20 cm", "Fremdfirma", u=2)
    neu("do1", 2, "torte", "dekoration", "Eistorte", "20 cm", "Frau Lorenz", zeit="11:30")
    neu("do2", 2, "tonne", "herstellung", "Eistonne", "", "Firma Hansen")
    neu("naechste", 7, "torte", "herstellung", "Eistorte", "18 cm", "Familie Nord")


def browser(fotos, admin, standort, tid, ids):
    from playwright.sync_api import sync_playwright
    os.makedirs(fotos, exist_ok=True)
    print("\nB Browser")
    mitte = tag(12)
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

        def sitzung(name, cookie, breite, hoehe, seiten):
            ctx = b.new_context(viewport={"width": breite, "height": hoehe})
            ctx.add_cookies([{"name": cookie.split("=")[0], "value": cookie.split("=", 1)[1].split(";")[0], "url": lt.BASIS}])
            pg = ctx.new_page()
            for datei, pfad in seiten:
                pg.goto(lt.BASIS + pfad)
                pg.wait_for_load_state("networkidle")
                pg.screenshot(path=os.path.join(fotos, f"{datei}_{name}.png"), full_page=True)
                melde("B", f"Seite {pfad} ohne Fehler ({name})", "Traceback" not in pg.content())
                if breite < 500:
                    breit = pg.evaluate("document.documentElement.scrollWidth > window.innerWidth + 4")
                    melde("B", f"keine waagerechte Verschiebung auf dem Handy: {pfad}", not breit)
            ctx.close()
        sitzung("computer", admin, 1280, 900, [("wochenplan", "/admin/produktion"), ("wochenplan_naechste", f"/admin/produktion?tag={tag(7)}"), ("mehr", "/admin/produktion/mehr"), ("produktion_uebersicht", "/admin/produktion?ansicht=liste"), ("produktion_fertig", "/admin/produktion?status=fertig"), ("produktionsauftrag_detail", f"/admin/produktion/aufgabe?id={tid}"),
                                              ("kalender_woche", f"/admin/kalender?ansicht=woche&datum={mitte}"), ("kalender_tag", f"/admin/kalender?ansicht=tag&datum={mitte}"),
                                              ("kalender_monat", f"/admin/kalender?ansicht=monat&datum={mitte}"), ("produktionstage_konfiguration", "/admin/produktion/regeln"),
                                              ("uebernahme", "/admin/produktion/uebernahme"), ("dashboard", "/admin")])
        sitzung("handy", admin, 390, 800, [("kalender_woche", f"/admin/kalender?ansicht=woche&datum={mitte}"), ("kalender_monat", f"/admin/kalender?ansicht=monat&datum={mitte}"),
                                           ("wochenplan", "/admin/produktion"), ("mehr", "/admin/produktion/mehr"), ("produktionsauftrag_detail", f"/admin/produktion/aufgabe?id={tid}"), ("produktion_uebersicht", "/admin/produktion?ansicht=liste"), ("produktion_fertig", "/admin/produktion?status=fertig")])
        sitzung("tablet", admin, 1024, 768, [("wochenplan", "/admin/produktion")])
        sitzung("computer_standort", standort, 1280, 900, [("standort_wochenplan", "/standort/produktion")])
        sitzung("handy_standort", standort, 390, 800, [("standort_produktion", "/standort/produktion?zeitraum=alle"), ("standort_wochenplan", "/standort/produktion")])
        b.close()


if __name__ == "__main__":
    sys.exit(main())
