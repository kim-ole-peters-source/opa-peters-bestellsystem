#!/usr/bin/env python3
"""Standortgeräte und Kundenabholung (29.12.2026) im laufenden Programm: Kundenauftrag suchen, Nachrichten mit PIN, Hinweis beim
Einstempeln, Kundenbestellungen heute mit Pflichtangabe, Tagesaufgaben mit PIN, Vermerk und roter Änderungswunsch in der Verwaltung.

Nur künstliche Daten, eigener Port.   Aufruf: python3 werkzeuge/standortgeraet_web.py [--fotos <Ordner>]
"""
import hashlib
import hmac
import json
import os
import shutil
import signal
import sqlite3
import sys
import urllib.parse
from datetime import date, timedelta

os.environ.setdefault("LASTTEST_PORT", "8791")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import sicherheit as sich  # noqa: E402

DATEN = "/tmp/op-standortgeraet"
DB = os.path.join(DATEN, "bestellsystem.db")
PW = "Kornfeld-Tulpe-5Q!Marzipan"
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else ""
ERG = []


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:5} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{detail}]" if detail != "" and not ok else ""))


def sql(q, *p, schreiben=False):
    con = sqlite3.connect(DB, timeout=30)
    try:
        erg = con.execute(q, p).fetchall()
        if schreiben:
            con.commit()
        return erg
    finally:
        con.close()


def senden(cookie, pfad, daten, seite):
    _, t, _ = lt.ruf(seite, cookie=cookie)
    st, antwort, kopf = lt.ruf(pfad, {**daten, "op_merkmal": lt.merkmal(t)}, cookie=cookie)
    return st, kopf.get("Location", ""), antwort


def nachricht(ort, person, text, uid=1):
    sql("INSERT INTO cockpit_messages (location_id, location_name, recipient_name, sender_role, sender_name, message, read_by_admin_at, created_at, unternehmen_id) "
        "VALUES (?,?,?,'admin','Backend',?,'x','29.12.2026 08:00',?)", ort, ort, person, text, uid, schreiben=True)


def auftrag(nr, name, tag, zeit, produkt, ort="schwarzenbek", zahl="offen", storniert=0):
    con = sqlite3.connect(DB, timeout=30)
    cur = con.execute("INSERT INTO kb_bestellungen (unternehmen_id, quelle, fremd_id, bestellnummer, kunde_name, kunde_telefon, abholdatum, abholzeit, status, eingegangen_am, standort, summe, waehrung, zahl_bestaetigt, storniert) "
                      "VALUES (1,'manuell',?,?,?,'040 1',?,?,'offen','2026-12-01T10:00:00',?,45,'EUR',?,?)", (nr, nr, name, tag, zeit, ort, zahl, storniert))
    con.execute("INSERT INTO kb_posten (bestellung_id, produkt, variante, menge, einzelpreis, gesamtpreis, unternehmen_id) VALUES (?,?,'',1,45,45,1)", (cur.lastrowid, produkt))
    con.commit()
    con.close()
    return cur.lastrowid


def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    env = {"OP_MAIL_KONTEN_DATEI": ""}
    pr = lt.starten(HIER, DATEN)
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)
    pfad = os.path.join(DATEN, "settings.json")
    e = json.load(open(pfad, encoding="utf-8"))
    import auftraege as au
    heute, morgen = au.heute(), (date.fromisoformat(au.heute()) + timedelta(days=1)).isoformat()
    schluessel = hashlib.sha256(b"opa-peters-mitarbeiter-pin|lasttest-geheimnis").digest()

    def ph(pin):
        return hmac.new(schluessel, pin.encode(), hashlib.sha256).hexdigest()
    e["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard", "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True, "full_assortment": True,
         "cockpit_tasks": [{"id": "t1", "title": "Vitrine putzen", "active": True}],
         "cockpit_orders": [{"id": "o1", "title": "Torte Handeintrag", "note": "Erdbeere", "pickup_date": heute, "active": True}, {"id": "o2", "title": "Zukunftstorte", "pickup_date": morgen, "active": True}]},
        {"id": "buechen", "name": "Büchen", "role": "standard", "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True, "full_assortment": True}]
    e["time_employees"] = [{"id": "m_anna", "name": "Anna Test", "active": True, "unternehmen_id": 1}, {"id": "m_ben", "name": "Ben Test", "active": True, "unternehmen_id": 1}]
    e["mitarbeiter_pins"] = {"m_anna": {"hash": ph("4827"), "gesetzt": "2026-12-01"}, "m_ben": {"hash": ph("7305"), "gesetzt": "2026-12-01"}}
    e["mitarbeiter_pin_pruefwert"] = ph("__pruefung__")
    json.dump(e, open(pfad, "w", encoding="utf-8"), ensure_ascii=False)
    pr = lt.starten(HIER, DATEN, env)
    try:
        schl = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Chef", "email": "chef@example.invalid", "passwort": PW, "passwort2": PW, "op_merkmal": lt.merkmal(t)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PW, "op_merkmal": lt.merkmal(t)})
        chef = lt.cookie_von(kopf, "admin")
        sz, bu = lt.anmelden("schwarzenbek", "StandortPasswortEins"), lt.anmelden("buechen", "StandortPasswortZwei")
        a1 = auftrag("SG-1", "Anna-Lena Müller", heute, "12:00", "Eistorte 20 cm")
        a2 = auftrag("SG-2", "Frau Schneider", heute, "14:00", "Eispralinen")
        a3 = auftrag("OPS-77C", "Herr Weber", heute, "16:00", "Eisvitrine")
        a4 = auftrag("SG-4", "Lena Vogt", morgen, "10:00", "Eistorte")
        auftrag("SG-5", "Müller Büchen", heute, "10:00", "Eistorte", ort="buechen")
        auftrag("SG-6", "Storno Kunde", heute, "10:00", "Eistorte", storniert=1)

        print("\nS1 Kundenauftrag suchen")
        _, t, _ = lt.ruf("/cockpit", cookie=sz)
        melde("S1a", "„Bestellsuche“ und „Eigene Bestellungen“ sind weg, „Kundenauftrag suchen“ ist da", "Bestellsuche" not in t and "Eigene Bestellungen" not in t and "Kundenauftrag suchen" in t)
        st, _, kopf = lt.ruf("/meine-bestellungen", cookie=sz)
        melde("S1b", "alte Adresse führt zu „Kundenauftrag suchen“", st in (302, 303) and kopf.get("Location") == "/standort/auftraege")

        def suche(text, cookie=sz):
            _, s, _ = lt.ruf("/standort/auftraege?suche=" + urllib.parse.quote(text), cookie=cookie)
            teil = s.split("Suchergebnis", 1)[-1].split("Heute abzuholen", 1)[0] if "Suchergebnis" in s else ""
            return [n for n in ("Anna-Lena Müller", "Frau Schneider", "Herr Weber", "Lena Vogt", "Müller Büchen") if n in teil]
        m = date.fromisoformat(morgen)
        for nr, text, soll in (("S1c", "Lena", ["Anna-Lena Müller", "Lena Vogt"]), ("S1d", "schnei", ["Frau Schneider"]), ("S1e", "mueller", ["Anna-Lena Müller"]),
                               ("S1f", f"{m.day}.{m.month}.", ["Lena Vogt"]), ("S1g", m.strftime("%d.%m.%Y"), ["Lena Vogt"]), ("S1h", m.strftime("%d.%m.%y"), ["Lena Vogt"]),
                               ("S1i", f"lena {m.day}.{m.month}.", ["Lena Vogt"]), ("S1j", "morgen", ["Lena Vogt"]), ("S1k", "OPS-77C", ["Herr Weber"])):
            melde(nr, f"Suche „{text}“ findet {', '.join(soll)}", suche(text) == soll, suche(text))
        melde("S1l", "Aufträge anderer Standorte bleiben verborgen", suche("Büchen") == [] and suche("Müller", bu) == ["Müller Büchen"], (suche("Büchen"), suche("Müller", bu)))
        z = au.suche_zerlegen
        jahr = date.fromisoformat(heute).year
        melde("S1m", "Datum in Worten, unmögliches Datum, Auftragsnummer mit Strichen", z(f"24. Dezember {jahr}") == ("", f"{jahr}-12-24") and z("45.13.") == ("45.13.", "") and z("WP-2026-12-24") == ("WP-2026-12-24", "") and z("3. Mail")[1] == "",
              (z(f"24. Dezember {jahr}"), z("45.13."), z("WP-2026-12-24"), z("3. Mail")))

        print("\nS2 Änderungswunsch rot in der Verwaltung")
        senden(sz, "/standort/auftrag/aenderung", {"id": a4, "text": "kundin hat angerufen und freut sich auf die torte", "bemerkung": "bitte <b>rückrufen</b>", "f_abholzeit": "11:00", "pin": "4827"}, f"/standort/auftrag?id={a4}")
        _, t, _ = lt.ruf(f"/admin/kundenbestellung?id={a4}", cookie=chef)
        melde("S2a", "Infotext steht im roten, fetten Feld (und wird maskiert)", '<p class="wunsch-text">kundin hat angerufen und freut sich auf die torte</p>' in t and '<p class="wunsch-text">bitte &lt;b&gt;rückrufen&lt;/b&gt;</p>' in t)

        print("\nS3 Nachrichten nur mit PIN")
        nachricht("schwarzenbek", "Anna Test", "Geheim fuer Anna")
        nachricht("buechen", "Anna Test", "Aus Buechen")
        nachricht("schwarzenbek", "Ben Test", "Geheim fuer Ben")
        nachricht("schwarzenbek", "Anna Test", "Fremdes Unternehmen", uid=99)
        _, t, _ = lt.ruf("/messages/select", cookie=sz)
        melde("S3a", "ohne PIN: weder Namen noch Inhalte", "Anna" not in t and "Ben Test" not in t and "Geheim" not in t and "Persönliche PIN" in t)
        st, _, kopf = lt.ruf("/messages?recipient=Anna+Test", cookie=sz)
        melde("S3b", "alte Adresse mit Name öffnet keinen Chat mehr", st in (302, 303) and kopf.get("Location") == "/messages/select")
        _, _, t = senden(sz, "/messages/open", {"pin": "0000"}, "/messages/select")
        melde("S3c", "falsche PIN: kein Inhalt, nichts als gelesen markiert", "Geheim" not in t and "stimmt nicht" in t and sql("SELECT COUNT(*) FROM cockpit_messages WHERE read_by_location_at IS NOT NULL")[0][0] == 0)
        _, _, t = senden(sz, "/messages/send", {"message": "ohne Anmeldung", "recipient_name": "Anna Test"}, "/messages/select")
        melde("S3d", "Senden ohne PIN-Sitzung abgewiesen, Text bleibt erhalten", sql("SELECT COUNT(*) FROM cockpit_messages WHERE sender_role='location'")[0][0] == 0 and 'name="entwurf" value="ohne Anmeldung"' in t)
        melde("S3e", "ohne Standort-Anmeldung kein Zugang", lt.ruf("/messages/select")[0] in (302, 303))

        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()

            def seite(cookie, breite, hoehe):
                c = b.new_context(viewport={"width": breite, "height": hoehe}, has_touch=breite < 1100)
                name, wert = cookie.split("=", 1)
                c.add_cookies([{"name": name, "value": wert, "url": lt.BASIS}])
                s = c.new_page()
                s.on("pageerror", lambda x: js.append(str(x)[:150]))
                return s

            def foto(s, name, ganz=False):
                if FOTOS:
                    os.makedirs(FOTOS, exist_ok=True)
                    s.wait_for_timeout(200)
                    s.screenshot(path=os.path.join(FOTOS, name), full_page=ganz)
            js = []
            s = seite(sz, 1024, 768)
            s.goto(lt.BASIS + "/standort/zeit?wunsch=beginn")
            s.fill("input[name=pin]", "4827")
            s.locator("form.zeit-pin button").click()
            melde("S3f", "vor dem Einstempeln noch kein Hinweisfenster", s.locator(".nachricht-hinweis").count() == 0)
            s.locator("button", has_text="Arbeitsbeginn").click()
            fenster = s.locator(".nachricht-hinweis")
            melde("S3g", "nach dem Einstempeln: Fenster nennt 2 ungelesene Nachrichten (auch vom anderen Standort), ohne Inhalt", fenster.is_visible() and "2 ungelesene" in fenster.inner_text() and "Geheim" not in s.content(), fenster.inner_text() if fenster.count() else "")
            foto(s, "2-hinweis-einstempeln.png")
            s.locator("[data-fenster-zu]").click()
            melde("S3h", "„Später“ schließt das Fenster, eingestempelt bleibt eingestempelt", not fenster.is_visible() and sql("SELECT COUNT(*) FROM zeit_ereignisse WHERE art='beginn'")[0][0] == 1)
            s.evaluate("document.querySelector('.nachricht-hinweis').hidden=false")
            s.locator(".nachricht-hinweis button", has_text="Jetzt lesen").click()
            t = s.content()
            melde("S3i", "„Jetzt lesen“ öffnet ohne zweite PIN nur Annas Nachrichten", "Geheim fuer Anna" in t and "Aus Buechen" in t and "Ben" not in s.locator("main").inner_text() and "Fremdes Unternehmen" not in t)
            melde("S3j", "nur Annas Nachrichten sind gelesen", sql("SELECT COUNT(*) FROM cockpit_messages WHERE read_by_location_at IS NOT NULL")[0][0] == 2)
            melde("S3k", "Name und PIN stehen nicht in der Adresse", "Anna" not in s.url and "4827" not in s.url)
            s.fill("textarea[name=message]", "Danke, erledigt")
            s.locator("button", has_text="Senden").click()
            s.wait_for_load_state()
            s.reload()
            z = sql("SELECT recipient_name, location_id, sender_role FROM cockpit_messages WHERE message='Danke, erledigt'")
            melde("S3l", "Antwort gespeichert, im zuletzt genutzten Gespräch; Neuladen sendet nicht doppelt", z == [("Anna Test", "buechen", "location")], z)
            foto(s, "3-nachrichten.png")
            _, t, _ = lt.ruf("/admin/messages?location=buechen&recipient=Anna+Test", cookie=chef)
            melde("S3m", "Verwaltung sieht die Antwort", "Danke, erledigt" in t)
            s.goto(lt.BASIS + "/standort/zeit?wunsch=ende")
            s.fill("input[name=pin]", "4827")
            s.locator("form.zeit-pin button").click()
            # Beginn zurücksetzen: Ende in derselben Minute lehnt die Zeiterfassung zu Recht ab
            sql("UPDATE time_entries SET beginn_utc=strftime('%Y-%m-%dT%H:%M', beginn_utc, '-5 minutes')", schreiben=True)
            with s.expect_navigation():
                s.locator("button", has_text="Arbeitsende").click()
            s.goto(lt.BASIS + "/standort/zeit?wunsch=beginn")
            s.fill("input[name=pin]", "4827")
            s.locator("form.zeit-pin button").click()
            s.locator("button", has_text="Arbeitsbeginn").click()
            s.wait_for_load_state()
            melde("S3n", "erneut eingestempelt, ohne ungelesene Nachricht kein Fenster", sql("SELECT COUNT(*) FROM zeit_ereignisse WHERE art='beginn'")[0][0] == 2 and s.locator(".nachricht-hinweis").count() == 0)

            print("\nS4 Kundenbestellungen heute")
            s.goto(lt.BASIS + "/cockpit")
            namen = s.locator(".abholung .abholung-text > b").all_inner_texts()
            melde("S4a", "ein Bereich mit genau den heutigen Bestellungen dieses Standorts, nach Uhrzeit", namen == ["Anna-Lena Müller", "Frau Schneider", "Herr Weber", "Torte Handeintrag"] and s.locator("h2", has_text="abholung").count() == 0, namen)
            foto(s, "1-tagesuebersicht.png", True)
            zeile = s.locator(f"#abholung-{a1}")
            zeile.locator("summary").click()
            zeile.locator("input[name=pin]").fill("4827")
            zeile.locator("button", has_text="Kunde hat abgeholt").click()
            s.wait_for_timeout(300)
            melde("S4b", "ohne Angabe „bezahlt oder Rechnung“ lässt sich nichts abschicken", sql("SELECT abholstatus FROM kb_bestellungen WHERE id=?", a1)[0][0] == "offen")
            _, ziel, _ = senden(sz, "/standort/auftrag/abholung", {"id": a1, "von": "heute", "abgeholt": "1", "pin": "4827"}, "/cockpit")
            melde("S4c", "auch der Server verlangt die Angabe", "error=" in ziel and sql("SELECT abholstatus FROM kb_bestellungen WHERE id=?", a1)[0][0] == "offen", ziel)
            zeile.locator("input[value=rechnung]").check()
            foto(s, "4-abholung-bestaetigen.png", True)
            zeile.locator("input[name=pin]").fill("0000")
            zeile.locator("button", has_text="Kunde hat abgeholt").click()
            s.wait_for_load_state()
            melde("S4d", "falsche PIN: Fehler sichtbar, Zeile offen, Auswahl erhalten", s.locator(".error").count() >= 1 and zeile.get_attribute("open") is not None and zeile.locator("input[value=rechnung]").is_checked())
            zeile.locator("input[name=pin]").fill("4827")
            zeile.locator("button", has_text="Kunde hat abgeholt").click()
            s.wait_for_load_state()
            z = sql("SELECT abholstatus, zahl_bestaetigt, rechnung_noetig, abgeholt_von FROM kb_bestellungen WHERE id=?", a1)[0]
            melde("S4e", "Rechnung gewünscht gespeichert", z == ("abgeholt", "offen", 1, "Anna Test"), z)
            senden(sz, "/standort/auftrag/abholung", {"id": a2, "von": "heute", "abgeholt": "1", "vermerk": "bezahlt", "pin": "7305"}, "/cockpit")
            z = sql("SELECT abholstatus, zahl_bestaetigt, rechnung_noetig, abgeholt_von FROM kb_bestellungen WHERE id=?", a2)[0]
            melde("S4f", "bezahlt gespeichert", z == ("abgeholt", "bezahlt", 0, "Ben Test"), z)
            _, ziel, _ = senden(bu, "/standort/auftrag/abholung", {"id": a3, "abgeholt": "1", "vermerk": "bezahlt", "pin": "7305"}, "/cockpit")
            melde("S4g", "fremder Standort kann nicht bestätigen", "error=" in ziel and sql("SELECT abholstatus FROM kb_bestellungen WHERE id=?", a3)[0][0] == "offen")
            senden(sz, "/cockpit/order-state", {"order_id": "o1", "vermerk": "rechnung", "pin": "0000"}, "/cockpit")
            ohne = sql("SELECT COUNT(*) FROM cockpit_item_states WHERE item_id='o1'")[0][0]
            senden(sz, "/cockpit/order-state", {"order_id": "o1", "vermerk": "rechnung", "pin": "7305"}, "/cockpit")
            melde("S4h", "von Hand hinterlegte Bestellung: nur mit PIN, Vermerk mit Name", ohne == 0 and sql("SELECT state, completed_by FROM cockpit_item_states WHERE item_id='o1'") == [("picked_invoice", "Ben Test")])
            _, t, _ = lt.ruf("/admin/aufgaben?art=auftraege", cookie=chef)
            melde("S4i", "… in der Verwaltung sichtbar", "Rechnung offen" in t and "bestätigt von Ben Test" in t)
            v = seite(chef, 1280, 900)
            v.goto(lt.BASIS + f"/admin/kundenbestellung?id={a1}")
            melde("S4j", "Vermerk steht sichtbar im Auftrag der Verwaltung (Rechnung)", v.locator(".akte-hinweis", has_text="Rechnung gewünscht").is_visible() and "Anna Test" in v.locator(".akte-hinweis").inner_text())
            foto(v, "5-verwaltung-vermerk.png")
            v.goto(lt.BASIS + f"/admin/kundenbestellung?id={a2}")
            melde("S4k", "Vermerk steht sichtbar im Auftrag der Verwaltung (bezahlt)", v.locator(".akte-hinweis", has_text="Bei Abholung bezahlt").is_visible())
            v.goto(lt.BASIS + f"/admin/kundenbestellung?id={a4}")
            stil = v.locator(".wunsch-text").first.evaluate("e => [getComputedStyle(e).color, getComputedStyle(e).fontWeight]")
            melde("S2b", "Infotext erscheint wirklich rot und fett", stil == ["rgb(161, 40, 40)", "700"], stil)
            v.evaluate("document.querySelectorAll('.wunsch-text').forEach(e => { if (e.children.length === 0) e.textContent = e.textContent.replace(/<.?b>/g, '') })")   # nur fürs Bild
            foto(v, "6-verwaltung-aenderungswunsch.png")

            print("\nS5 Tagesaufgaben nur mit PIN")
            _, ziel, _ = senden(sz, "/cockpit/task", {"task_id": "t1", "state": "done", "completed_by": "Anna Test"}, "/cockpit")
            melde("S5a", "nur mit Name geht es nicht mehr", "error=" in ziel and not sql("SELECT 1 FROM cockpit_item_states WHERE item_id='t1'"), ziel)
            s.goto(lt.BASIS + "/cockpit")
            s.locator(".cockpit-task-form button").click()
            fenster = s.locator("#taskCompleteModal")
            melde("S5b", "Fenster fragt nur die PIN ab, keine Namensliste", fenster.is_visible() and fenster.locator("select").count() == 0 and "Anna" not in fenster.inner_text())
            foto(s, "7-tagesaufgabe-pin.png")
            s.fill("#taskCompletePin", "7305")
            s.keyboard.press("Enter")
            s.wait_for_load_state()
            s.wait_for_timeout(300)
            melde("S5c", "mit PIN abgehakt, Person gespeichert", sql("SELECT completed_by, mitarbeiter_id FROM cockpit_item_states WHERE item_id='t1'") == [("Ben Test", "m_ben")])
            _, ziel, _ = senden(sz, "/cockpit/task", {"task_id": "t1", "state": "open"}, "/cockpit")
            melde("S5d", "Zurücknehmen ohne PIN abgewiesen", bool(sql("SELECT 1 FROM cockpit_item_states WHERE item_id='t1'")))
            s.locator(".cockpit-task-form button").click()
            s.fill("#taskCompletePin", "4827")
            s.locator("#taskCompleteConfirm").click()
            s.wait_for_load_state()
            s.wait_for_timeout(300)
            melde("S5e", "Zurücknehmen mit PIN möglich", not sql("SELECT 1 FROM cockpit_item_states WHERE item_id='t1'"))

            print("\nS6 Darstellung")
            breit = []
            h = seite(sz, 390, 844)
            for ad in ("/cockpit", "/standort/auftraege?suche=lena", f"/standort/auftrag?id={a3}", "/messages/select"):
                h.goto(lt.BASIS + ad)
                if h.evaluate("document.documentElement.scrollWidth - innerWidth") > 1:
                    breit.append(ad)
            melde("S6a", "am Handy kein waagerechtes Scrollen", not breit, breit)
            h.goto(lt.BASIS + "/standort/auftraege?suche=lena")
            foto(h, "8-suche-handy.png")
            melde("S6b", "keine Skriptfehler", not js, js)
            melde("S6c", "keine PIN in Verlauf oder Protokoll", not any(x in json.dumps(sql("SELECT * FROM kb_verlauf") + sql("SELECT * FROM sich_protokoll")) for x in ('4827"', '7305"')))
            b.close()
    finally:
        pr.send_signal(signal.SIGTERM)
        pr.wait(timeout=30)
    print(f"\n{sum(ERG)} von {len(ERG)} bestanden")
    return 0 if all(ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
