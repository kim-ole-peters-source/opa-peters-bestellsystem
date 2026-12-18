#!/usr/bin/env python3
"""Sperrkalender: isolierte HTTP- und Datenbankproben, ohne Produktivzugriff."""
import hashlib
import hmac
import json
import os
import sqlite3
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("LASTTEST_PORT", "8798")
import lasttest as lt
import onlineshop as op
import termine as term
import kundenbestellungen as kb

SECRET = "nur-kuenstlicher-sperrkalender-test"
PW = "Testkonto-Kalender-4!Muster"
COUNT = 0


def ok(text, condition):
    global COUNT
    assert condition, text
    COUNT += 1
    print(f"OK {COUNT:02d} {text}", flush=True)


def snapshot(rev, rows, sig=True, wrong=False):
    data = json.dumps({"typ": "wordpress-sperrtage-v1", "revision": rev, "sperren": rows}, separators=(",", ":")).encode()
    headers = {"Content-Type": "application/json"}
    if sig:
        headers["X-OP-Sperrtage-Signatur"] = hmac.new(
            b"falsch" if wrong else SECRET.encode(), b"op-sperrtage-v1\n" + data, hashlib.sha256
        ).hexdigest()
    request = urllib.request.Request(lt.BASIS + "/api/shop/wordpress-sperrtage", data=data, headers=headers)
    try:
        with lt.OEFFNER.open(request, timeout=15) as result:
            return result.status, json.loads(result.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def main():
    with tempfile.TemporaryDirectory(prefix="opa-sperrkalender-") as tmp:
        lt.NOTZUGANG = ""
        os.environ["LASTTEST_SERVERLOG"] = tmp + "/server.log"
        pr = lt.starten(str(ROOT), tmp, {"WEBSHOP_SECRET": SECRET, "OP_MAIL_KONTEN_DATEI": ""})
        try:
            k = Path(tmp, "ersteinrichtung.txt").read_text().strip()
            _, html, _ = lt.ruf("/admin/ersteinrichtung")
            lt.ruf("/admin/ersteinrichtung", {"schluessel":k, "name":"Test Betreiber", "email":"chef@example.invalid", "passwort":PW, "passwort2":PW,"op_merkmal":lt.merkmal(html)})
            _, html, _ = lt.ruf("/admin/login")
            _, _, kopf = lt.ruf("/admin/login", {"email":"chef@example.invalid", "passwort":PW, "op_merkmal":lt.merkmal(html)})
            cookie = lt.cookie_von(kopf, "admin")
            ok("Testverwaltung angemeldet", bool(cookie))
            day = date.today() + timedelta(days=31)
            tag = lambda i: (day + timedelta(days=i)).isoformat()
            monat = tag(0)[:7]
            pfad = "/admin/shop/regeln?sperrmonat=" + monat
            status, html, _ = lt.ruf(pfad, cookie=cookie)
            ok("Regelseite mit Monatskalender und Auswahl", status == 200 and 'name="tage"' in html and 'sperren_zeitraum' in html and 'sperrkalender.css' in html)
            ok("Ungesicherte WordPress-Verbindung deutlich sichtbar", "noch nicht synchronisiert" in html)
            csrf = lt.merkmal(html)
            def admin(data):
                data["op_merkmal"] = csrf
                data["sperrmonat"] = monat
                return lt.ruf("/admin/shop/aktion", urllib.parse.urlencode(data, doseq=True).encode(), cookie=cookie)

            db = sqlite3.connect(Path(tmp, "bestellsystem.db"))
            db.row_factory = sqlite3.Row
            def rows():
                return [tuple(x) for x in db.execute("SELECT datum,art,grund FROM shop_sperrtage WHERE unternehmen_id=1 ORDER BY datum,art")]
            def unveraendert():
                return [tuple(x) for x in db.execute("SELECT * FROM shop_einstellungen ORDER BY unternehmen_id,schluessel")], [tuple(x) for x in db.execute("SELECT * FROM kb_bestellungen ORDER BY id")]
            db.execute("INSERT INTO kb_bestellungen(fremd_id,bestellnummer,unternehmen_id,kunde_name,abholdatum,status,quelle,eingegangen_am) VALUES(?,?,?,?,?,?,?,?)", ("TEST-BESTAND", "TEST-BESTAND", 1, "Künstlicher Bestand", tag(0), "offen", "webshop", tag(0)))
            db.execute("INSERT INTO shop_sperrtage(unternehmen_id,datum,art,grund) VALUES(?,?,?,?)", (2,tag(14),"","TEST fremder Mandant"))
            db.commit()
            basis = unveraendert()
            ok("Einzelner Tag speicherbar", admin(dict(aktion="sperre_neu", datum=tag(0), art="", grund="TEST intern vertraulich"))[0] == 303 and len(rows()) == 1)
            ok("Mehrere Tage gemeinsam, produktbezogen", admin(dict(aktion="sperren_mehrfach", tage=[tag(1),tag(3)], art=term.ART_TORTE, grund="TEST"))[0] == 303 and len(rows()) == 3)
            ok("Zeitraum: beide Endpunkte enthalten", admin(dict(aktion="sperren_zeitraum", von=tag(5),bis=tag(7),art=term.ART_PRALINE,grund="TEST"))[0] == 303 and len(rows()) == 6)
            vorher = rows()
            admin(dict(aktion="sperren_mehrfach", tage=[tag(1),tag(3)], art=term.ART_TORTE))
            ok("Wiederholung erzeugt keine doppelten Einträge", rows() == vorher)
            for form in [dict(aktion="sperren_zeitraum",von=tag(7),bis=tag(5),art=""),dict(aktion="sperren_mehrfach",tage=[tag(8),"2027-02-31"],art=""),dict(aktion="sperre_neu",datum=tag(8),art="Tippfehler"),dict(aktion="sperren_zeitraum",von="2026-01-01",bis="2029-01-01",art="")]:
                admin(form)
                ok("Fehlerhafte Eingabe ändert keine Sperren: " + form["aktion"], rows() == vorher)
            rev = int(time.time() * 1000)
            wp = [{"datum":tag(0), "art":""},{"datum":tag(9),"art":term.ART_TORTE},{"datum":tag(11),"art":term.ART_VITRINE}]
            ok("Ohne Signatur und mit falscher Signatur abgewiesen", snapshot(rev,wp,False)[0] == 401 and snapshot(rev,wp,wrong=True)[0] == 401)
            ok("Signiertes WordPress-Abbild akzeptiert", snapshot(rev,wp)[0] == 200)
            ok("Identische Wiederholung akzeptiert, ohne Duplikate", snapshot(rev,wp)[0] == 200 and db.execute("SELECT count(*) FROM shop_wordpress_sperrtage").fetchone()[0] == 3)
            ok("Älteres Abbild abgewiesen", snapshot(rev-1,[])[0] == 409)
            ok("Ungültiges neuestes Abbild verändert nichts", snapshot(rev+1,[{"datum":tag(12),"art":"fremd"}])[0] == 400 and db.execute("SELECT count(*) FROM shop_wordpress_sperrtage").fetchone()[0] == 3)
            status, html,_ = lt.ruf(pfad,cookie=cookie)
            ok("Beide Quellen separat dargestellt", status == 200 and "I+W" in html and "In WordPress verwalten" in html and "zuletzt übernommen" in html)
            url = "/api/shop/sperrtage?" + urllib.parse.urlencode({"von":tag(0),"bis":tag(15),"unternehmen_id":2})
            status, body, _ = lt.ruf(url)
            body = json.loads(body)
            ok("Öffentlicher Export enthält nur interne Sperren, keine vertraulichen Gründe", status == 200 and len(body["sperren"]) == 6 and all(set(x)=={"datum","art"} for x in body["sperren"]) and not {tag(9),tag(14)}.intersection(x["datum"] for x in body["sperren"]))
            op.init(str(Path(tmp,"bestellsystem.db")), SECRET,tmp,kb)
            con = op._db()
            try:
                def frei(art,i,vorlauf=0,vitrinen=None):
                    return op.tag_pruefen(con,1,{"zeilen":[{"art":art,"vorlauf_tage":vorlauf}],"vitrinen":vitrinen or []}, day+timedelta(days=i), date.today())
                ok("Globale Sperre gilt für Torten und Pralinen", not frei(term.ART_TORTE,0)[0] and not frei(term.ART_PRALINE,0)[0])
                ok("WordPress-Tortensperre gilt nur für Torte", not frei(term.ART_TORTE,9)[0] and frei(term.ART_PRALINE,9)[0])
                ok("Rückgabetag bei Vitrinen berücksichtigt", not frei(term.ART_VITRINE,10,vitrinen=[{"geraet_groesse":"klein","miettage":1,"menge":1}])[0] and "Rückgabe" in frei(term.ART_VITRINE,10,vitrinen=[{"geraet_groesse":"klein","miettage":1,"menge":1}])[1])
                ok("Vorlauf gilt weiterhin", not frei(term.ART_TORTE,13,100)[0])
                ident = db.execute("SELECT id FROM shop_sperrtage WHERE datum=? AND unternehmen_id=1", (tag(0),)).fetchone()[0]
                admin(dict(aktion="sperre_loeschen",sperr_id=ident))
                ok("Interne Freigabe lässt WordPress-Sperre wirksam", not frei(term.ART_TORTE,0)[0] and len(rows()) == 5)
                op.sperrtag_setzen(con,1,tag(0),"","TEST")
                ok("Leeres neues WordPress-Abbild löscht nur WordPress-Sperren", snapshot(rev+2,[])[0] == 200 and len(rows()) == 6 and not frei(term.ART_TORTE,0)[0] and frei(term.ART_TORTE,9)[0])
                ok("Vorlauf-/Shop-Einstellungen und existierende Bestellung unverändert", unveraendert()==basis and len(basis[1])==1)
                ok("Sperren fremder Mandanten unverändert und in Mandant 1 unwirksam", db.execute("SELECT count(*) FROM shop_sperrtage WHERE unternehmen_id=2").fetchone()[0]==1 and frei(term.ART_TORTE,14)[0])
            finally:
                con.close()
                db.close()
            # Autorisierung: auch bei vorhandener CSRF-Marke kein Schreibzugriff ohne Admin.
            vorher = lt.ruf(url)[1]
            lt.ruf("/admin/shop/aktion", {"aktion":"sperre_neu","datum":tag(12),"art":"","op_merkmal":csrf})
            ok("Unangemeldeter Schreibversuch unwirksam", lt.ruf(url)[1]==vorher)
            print(f"{COUNT} Prüfungen bestanden.",flush=True)
        except Exception:
            print(Path(tmp,"server.log").read_text()[-5000:],file=sys.stderr)
            raise
        finally:
            pr.terminate()
            try: pr.wait(timeout=10)
            except Exception: pr.kill()

if __name__ == "__main__":
    main()
