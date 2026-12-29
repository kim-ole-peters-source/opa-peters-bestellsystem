"""Bestellabgleich: Ausfall der Zentrale, Wiederanlauf, Nachladen, Datensicherheit, Belastung.

Eigene Testinstanz der Zentrale (Testmodus, eigener Port, nur künstliche Daten) und eine
nachgebaute Webseite, die das Protokoll des WordPress-Plugins
``wordpress/opa-peters-bestelluebertragung`` spricht (unterschriebene Anfragen und Antworten,
Ausgangsliste bis zur Bestätigung). Keine echte Webseite, keine echten Kundendaten.

Aufruf:  python3 werkzeuge/bestellabgleich_test.py [--menge 2000]
"""
import hashlib
import hmac
import json
import os
import re
import shutil
import signal
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

os.environ.setdefault("LASTTEST_PORT", "8791")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402

DATEN = "/tmp/op-bestellabgleich"
PASSWORT = "Kornfeld-Tulpe-5Q!Marzipan"
GEHEIM = "abgleich-test-geheimnis-nur-kuenstlich-0123456789"
WP_PORT = 8792
MENGE = int(sys.argv[sys.argv.index("--menge") + 1]) if "--menge" in sys.argv else 2000
ERG = []


def melde(nr, text, ok, detail=""):
    ERG.append(bool(ok))
    print(f"{nr:6} {'OK    ' if ok else 'FEHLER'} {text}" + (f"   [{detail}]" if detail and not ok else ""), flush=True)


def sql(abfrage, *par):
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=60)
    try:
        return con.execute(abfrage, par).fetchall()
    finally:
        con.close()


# ---------------------------------------------------------------- nachgebaute Webseite (Protokoll des Plugins)

class Webseite:
    """Ausgangsliste wie {prefix}opbu_ausgang: jede Sendung bleibt offen, bis die Zentrale bestätigt."""

    def __init__(self):
        self.sperre = threading.Lock()
        self.ausgang = {}          # (quelle, fremd_id) -> dict(daten, status, zeile, datum)
        self.zeile = 0
        self.nonces = set()
        self.erreichbar = True
        self.anfragen = 0
        self.unterschrift_falsch = 0

    def bestellung(self, daten, zentrale_url):
        """Wie das Plugin: VOR dem Senden mitschreiben, dann senden, bei {"ok": true} bestätigen."""
        rumpf = json.dumps(daten, ensure_ascii=False).encode("utf-8")
        schluessel = (daten.get("quelle") or "webshop", str(daten["fremd_id"]))
        with self.sperre:
            self.zeile += 1
            self.ausgang[schluessel] = {"daten": daten, "status": "offen", "zeile": self.zeile, "datum": daten["bestellt_am"]}
        sig = hmac.new(GEHEIM.encode(), rumpf, hashlib.sha256).hexdigest()
        req = urllib.request.Request(zentrale_url, data=rumpf, headers={"Content-Type": "application/json", "X-OP-Signatur": sig})
        try:
            with urllib.request.urlopen(req, timeout=20) as a:
                ok = a.status == 200 and json.loads(a.read()).get("ok")
        except Exception:
            ok = False
        if ok:
            with self.sperre:
                self.ausgang[schluessel]["status"] = "bestaetigt"
        return ok

    def offen(self):
        with self.sperre:
            return [k for k, v in self.ausgang.items() if v["status"] != "bestaetigt"]

    # -- Schnittstelle
    def kanonisch(self, methode, route, parameter, zeit, nonce, rumpf):
        abfrage = "&".join(f"{k}={parameter[k]}" for k in sorted(parameter))
        return "\n".join(["op-abgleich-v1", zeit, nonce, methode, route, abfrage, hashlib.sha256(rumpf).hexdigest()]).encode()

    def eintrag(self, k, v, mit_dok):
        d = dict(v["daten"])
        hat = bool(d.get("dokumente"))
        if not mit_dok:
            d.pop("dokumente", None)
        return {"zeile": v["zeile"], "quelle": k[0], "fremd_id": k[1], "bestellnummer": d.get("bestellnummer"), "bestelldatum": v["datum"],
                "herkunft": "uebertragung", "status_webseite": v["status"], "stand": self.stand(v["daten"]), "hat_dokumente": hat, "daten": d}

    @staticmethod
    def stand(daten):
        return hashlib.sha256(json.dumps(daten, ensure_ascii=False).encode("utf-8")).hexdigest()

    def bearbeiten(self, methode, pfad, kopf, rumpf):
        self.anfragen += 1
        teile = urlsplit(pfad)
        route = teile.path.rstrip("/").split("/")[-1]
        parameter = dict(parse_qsl(teile.query))
        zeit, nonce, sig = kopf.get("X-OP-Zeit", ""), kopf.get("X-OP-Nonce", ""), kopf.get("X-OP-Signatur", "")
        erwartet = hmac.new(GEHEIM.encode(), self.kanonisch(methode, route, parameter, zeit, nonce, rumpf), hashlib.sha256).hexdigest()
        if not zeit.isdigit() or abs(time.time() - int(zeit)) > 300 or not hmac.compare_digest(erwartet, sig) or nonce in self.nonces:
            self.unterschrift_falsch += 1
            return 401, {"code": "opbu_signatur"}, nonce
        self.nonces.add(nonce)
        with self.sperre:
            if route == "status":
                return 200, {"ok": True, "version": "1.0.0", "bestellarten": [{"schluessel": "eisbecher_catering", "name": "Eisbecher-Catering"}]}, nonce
            if route == "bestellungen":
                pro = min(25, int(parameter.get("pro_seite") or 10))
                if parameter.get("modus") == "offen":
                    nach = int(parameter.get("nach") or 0)
                    zeilen = sorted((v["zeile"], k) for k, v in self.ausgang.items() if v["status"] != "bestaetigt" and v["zeile"] > nach)[:pro]
                    return 200, {"ok": True, "eintraege": [self.eintrag(k, self.ausgang[k], False) for _, k in zeilen]}, nonce
                von, bis = parameter["von"], parameter["bis"]
                liste = sorted((v["datum"], v["zeile"], k) for k, v in self.ausgang.items() if von <= v["datum"][:10] <= bis)
                seite = int(parameter.get("seite") or 1)
                stueck = liste[(seite - 1) * pro: seite * pro]
                return 200, {"ok": True, "seite": seite, "seiten": max(1, -(-len(liste) // pro)), "gesamt": len(liste),
                             "eintraege": [self.eintrag(k, self.ausgang[k], False) for _, _, k in stueck]}, nonce
            if route == "eintrag":
                k = (parameter.get("quelle"), parameter.get("fremd_id"))
                if k not in self.ausgang:
                    return 404, {"code": "opbu_unbekannt"}, nonce
                return 200, dict({"ok": True}, **self.eintrag(k, self.ausgang[k], True)), nonce
            if route == "bestaetigen":
                for e in json.loads(rumpf or b"{}").get("eintraege", []):
                    k = (e.get("quelle"), str(e.get("fremd_id")))
                    if k in self.ausgang and e.get("stand") in (None, self.stand(self.ausgang[k]["daten"])):
                        self.ausgang[k]["status"] = "bestaetigt"
                return 200, {"ok": True}, nonce
        return 404, {}, nonce


WEB = Webseite()


class WebHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _antwort(self, methode):
        if not WEB.erreichbar:
            self.send_response(503)
            self.end_headers()
            return
        n = int(self.headers.get("Content-Length") or 0)
        rumpf = self.rfile.read(n) if n else b""
        code, daten, nonce = WEB.bearbeiten(methode, self.path, self.headers, rumpf)
        inhalt = json.dumps(daten, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        if code == 200:
            self.send_header("X-OP-Signatur", hmac.new(GEHEIM.encode(), b"op-abgleich-antwort-v1\n" + nonce.encode() + b"\n" + inhalt, hashlib.sha256).hexdigest())
        self.send_header("Content-Length", str(len(inhalt)))
        self.end_headers()
        self.wfile.write(inhalt)

    def do_GET(self):
        self._antwort("GET")

    def do_POST(self):
        self._antwort("POST")


# ---------------------------------------------------------------- Testdaten

PRODUKTE = [("Eistorte Erdbeere", "20 cm", "torte"), ("Eispralinen-Box", "12 Stück", "praline"), ("Hochzeitseistorte drei Etagen", "", "torte")]


def bestellung(nr, bestellt_am, art):
    tag = (datetime.fromisoformat(bestellt_am) + timedelta(days=5)).date().isoformat()
    if art == "vitrine":
        return {"quelle": "reservierung", "fremd_id": str(nr), "bestellnummer": f"OPV-{nr:06d}", "bestellt_am": bestellt_am, "kunde_name": f"Kundin {nr}",
                "kunde_email": f"k{nr}@example.invalid", "kunde_telefon": "040 0000000", "abholdatum": tag, "rueckgabe": tag, "standort": "Schwarzenbek",
                "summe": 120.0, "posten": [{"produkt": "Eisvitrine 4 Schalen", "menge": 1, "einzelpreis": 120, "gesamtpreis": 120}]}
    if art == "tonne":
        return {"quelle": "eistonne", "fremd_id": str(nr), "bestellnummer": f"OPE-{nr:06d}", "bestellt_am": bestellt_am, "kunde_name": f"Kunde {nr}",
                "kunde_email": f"k{nr}@example.invalid", "abholdatum": tag, "summe": 90.0, "posten": [{"produkt": "Eistonne 5 Liter", "menge": 1, "einzelpreis": 90, "gesamtpreis": 90}]}
    if art == "neu":
        return {"quelle": "eisbecher_catering", "fremd_id": str(nr), "bestellnummer": f"OPC-{nr:06d}", "bestellt_am": bestellt_am, "kunde_name": f"Firma {nr}",
                "abholdatum": tag, "summe": 300.0, "posten": [{"produkt": "Eisbecher-Catering 50 Personen", "menge": 1, "einzelpreis": 300, "gesamtpreis": 300}]}
    produkt, variante, pa = PRODUKTE[{"torte": 0, "praline": 1, "hochzeit": 2}[art]]
    return {"quelle": "webshop", "fremd_id": str(nr), "bestellnummer": f"WC-{nr}", "bestellt_am": bestellt_am, "kunde_name": f"Kundin {nr}",
            "kunde_email": f"k{nr}@example.invalid", "kunde_telefon": "040 0000000", "kunde_adresse": "Teststraße 1\n21493 Schwarzenbek",
            "abholdatum": tag, "abholzeit": "14:00", "standort": "Schwarzenbek", "summe": 45.5, "zahlart": "Zahlung bei Abholung", "zahlstatus": "offen",
            "kundennotiz": "ohne Nüsse", "posten": [{"produkt": produkt, "variante": variante, "menge": 1, "einzelpreis": 45.5, "gesamtpreis": 45.5, "produktart": pa}]}


ARTEN = ["torte", "praline", "hochzeit", "vitrine", "tonne", "neu"]


def rss_kb(pid):
    try:
        for z in open(f"/proc/{pid}/status"):
            if z.startswith("VmHWM:"):
                return int(z.split()[1])
    except OSError:
        pass
    return 0


def warte_bis(bedingung, sekunden):
    ende = time.time() + sekunden
    while time.time() < ende:
        if bedingung():
            return True
        time.sleep(1)
    return bedingung()


# ---------------------------------------------------------------- Ablauf

def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN = DATEN
    lt.NOTZUGANG = ""
    server = ThreadingHTTPServer(("127.0.0.1", WP_PORT), WebHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    umgebung = {"WEBSHOP_SECRET": GEHEIM, "OP_MAIL_KONTEN_DATEI": "", "SUCHE_INTERVALL": "3600", "BENACHRICHTIGUNG_INTERVALL": "3600",
                "WORDPRESS_ABGLEICH_URL": f"http://127.0.0.1:{WP_PORT}/wp-json/opa-peters/v1/abgleich",
                "OP_ABGLEICH_START_SEKUNDEN": "5", "OP_ABGLEICH_TAKT_SEKUNDEN": "8"}
    zentrale = lt.BASIS + "/api/webshop-bestellung"
    jetzt = datetime.now().replace(microsecond=0)
    p = lt.starten(HIER, DATEN, umgebung)
    nr = 1000
    try:
        schluessel = open(os.path.join(DATEN, "ersteinrichtung.txt")).read().strip()
        _, text, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schluessel, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": PASSWORT,
                                          "passwort2": PASSWORT, "op_merkmal": lt.merkmal(text)})
        _, t, _ = lt.ruf("/admin/login")
        _, _, kopf = lt.ruf("/admin/login", {"email": "chef@example.invalid", "passwort": PASSWORT, "op_merkmal": lt.merkmal(t)})
        admin = lt.cookie_von(kopf, "admin")
        melde("B0", "Testinstanz und Verwaltungsanmeldung", bool(admin))

        print("\nB1 Normalbetrieb")
        normal = []
        for i, art in enumerate(ARTEN):
            nr += 1
            normal.append(nr)
            WEB.bestellung(bestellung(nr, (jetzt - timedelta(hours=10, minutes=i)).isoformat(sep=" "), art), zentrale)
        melde("B1a", "6 Bestellungen aller Arten direkt übertragen und bestätigt", not WEB.offen() and sql("SELECT COUNT(*) FROM kb_bestellungen")[0][0] == 6)

        # Stornierung auf der Webseite und mehrfaches Senden (stündliches Nachfassen) – mit eigenen Nummern, danach entfernt
        def status(n):
            return sql("SELECT storniert, status, sync_geschuetzt FROM kb_bestellungen WHERE fremd_id=?", str(n))[0]

        def schicken(n, art, stand, **mehr):
            d = bestellung(n, (jetzt - timedelta(hours=9)).isoformat(sep=" "), art)
            d.update({"bestellstatus": stand, "status": "erledigt" if stand in ("cancelled", "completed") else "offen"}, **mehr)
            WEB.bestellung(d, zentrale)
        schicken(901, "vitrine", "confirmed")
        folge = lambda: sql("SELECT version FROM auf_aktualisierung WHERE bestell_id=(SELECT id FROM kb_bestellungen WHERE fremd_id='901')")
        posten = lambda: sql("SELECT id FROM kb_posten WHERE bestellung_id=(SELECT id FROM kb_bestellungen WHERE fremd_id='901')")
        vorher = (folge(), posten())
        schicken(901, "vitrine", "confirmed")
        melde("B1c", "Dieselbe Sendung zweimal: ein Auftrag, keine Folgearbeiten, Positionen unberührt",
              (folge(), posten()) == vorher and sql("SELECT COUNT(*) FROM kb_bestellungen WHERE fremd_id='901'")[0][0] == 1)
        schicken(901, "vitrine", "cancelled")
        melde("B1d", "Stornierung der Webseite kommt an", status(901)[0] == 1, str(status(901)))
        schicken(901, "vitrine", "confirmed")
        melde("B1e", "„Wieder aktivieren“ auf der Webseite kommt an", status(901)[:2] == (0, "offen"), str(status(901)))
        schicken(902, "torte", "processing")
        sql_schreiben("UPDATE kb_bestellungen SET sync_geschuetzt=1, kunde_name='Hier geändert' WHERE fremd_id='902'")
        schicken(902, "torte", "cancelled", kunde_name="ÜBERSCHRIEBEN")
        melde("B1f", "Auch bearbeiteter Auftrag wird storniert, sein Inhalt bleibt",
              status(902)[0] == 1 and sql("SELECT kunde_name FROM kb_bestellungen WHERE fremd_id='902'")[0][0] == "Hier geändert")
        schicken(903, "torte", "processing")
        sql_schreiben("UPDATE kb_bestellungen SET status='erledigt', abholstatus='abgeholt' WHERE fremd_id='903'")
        schicken(903, "torte", "refunded")
        melde("B1g", "Abgeholter Auftrag wird durch spätere Erstattung nicht storniert", status(903)[0] == 0)
        schicken(904, "torte", "processing")
        bid = sql("SELECT id FROM kb_bestellungen WHERE fremd_id='904'")[0][0]
        sql_schreiben("UPDATE kb_bestellungen SET storniert=1, sync_geschuetzt=1 WHERE id=?", bid)
        sql_schreiben("INSERT INTO kb_verlauf (bestellung_id, zeit, art, wer) VALUES (?, '2026-12-28 10:00:00', 'storniert', 'Test Betreiber')", bid)
        schicken(904, "torte", "on-hold")
        melde("B1h", "Eine hier vorgenommene Stornierung hebt die Webseite nicht auf", status(904)[0] == 1)
        schicken(905, "vitrine", "cancelled")
        melde("B1i", "Schon storniert eintreffender Vorgang erzeugt keine Aufgabe „neue Bestellung“",
              status(905)[0] == 1 and not sql("SELECT 1 FROM auf_aufgaben WHERE bezug_id=(SELECT id FROM kb_bestellungen WHERE fremd_id='905')"))
        for n in range(901, 906):
            sql_schreiben("DELETE FROM kb_posten WHERE bestellung_id=(SELECT id FROM kb_bestellungen WHERE fremd_id=?)", str(n))
            sql_schreiben("DELETE FROM kb_bestellungen WHERE fremd_id=?", str(n))
            WEB.ausgang = {k: v for k, v in WEB.ausgang.items() if k[1] != str(n)}

        # Bearbeitete und gelöschte Bestellung vorbereiten
        geschuetzt = sql("SELECT id FROM kb_bestellungen WHERE fremd_id=?", str(normal[0]))[0][0]
        sql_schreiben("UPDATE kb_bestellungen SET sync_geschuetzt=1, interne_notiz='in der Verwaltung bearbeitet' WHERE id=?", geschuetzt)
        weg = sql("SELECT id FROM kb_bestellungen WHERE fremd_id=?", str(normal[1]))[0][0]
        _, t, _ = lt.ruf(f"/admin/kundenbestellung?id={weg}", cookie=admin)
        st, _, k = lt.ruf("/admin/kundenbestellung/loeschen", {"id": weg, "sicher": "ja", "op_merkmal": lt.merkmal(t)}, cookie=admin)
        melde("B1b", "Eine Bestellung bewusst gelöscht (Merkzettel)", sql("SELECT COUNT(*) FROM kb_geloescht WHERE fremd_id=?", str(normal[1]))[0][0] == 1)

        print("\nB2 Mehrstündiger Ausfall der Zentrale (6 Stunden Bestellungen, Zentrale aus)")
        p.send_signal(signal.SIGKILL)       # harter Absturz, wie beim Speichermangel
        p.wait(timeout=30)
        ausfall = []
        for i in range(60):
            nr += 1
            ausfall.append(nr)
            minuten = 360 - i * 6        # über 6 Stunden verteilt
            WEB.bestellung(bestellung(nr, (jetzt - timedelta(minutes=minuten)).isoformat(sep=" "), ARTEN[i % len(ARTEN)]), zentrale)
        # Die geänderte Fassung einer bearbeiteten Bestellung und die gelöschte kommen erneut
        d = bestellung(normal[0], (jetzt - timedelta(hours=10)).isoformat(sep=" "), "torte"); d["kunde_name"] = "ÜBERSCHRIEBEN"
        WEB.bestellung(d, zentrale)
        WEB.bestellung(bestellung(normal[1], (jetzt - timedelta(hours=10)).isoformat(sep=" "), "praline"), zentrale)
        # Kundin ändert während des Ausfalls eine vorhandene, in der Verwaltung NICHT bearbeitete Bestellung
        d = bestellung(normal[3], (jetzt - timedelta(hours=10)).isoformat(sep=" "), "vitrine")
        d["abholdatum"], d["summe"], neuer_tag = "2027-02-20", 155.0, "2027-02-20"
        WEB.bestellung(d, zentrale)
        # eine Bestellung mit Bestellbestätigung (PDF)
        nr += 1
        mit_pdf = bestellung(nr, (jetzt - timedelta(hours=2)).isoformat(sep=" "), "torte")
        import base64
        mit_pdf["dokumente"] = [{"art": "bestaetigung", "titel": "Bestellbestätigung", "dateiname": f"bestaetigung-{nr}.pdf",
                                 "inhalt_base64": base64.b64encode(b"%PDF-1.4\n%kuenstlich\n" + b"x" * 200000).decode()}]
        WEB.bestellung(mit_pdf, zentrale)
        ausfall.append(nr)
        offen_vorher = len(WEB.offen())
        melde("B2a", "Während des Ausfalls: alle 64 Sendungen in der Ausgangsliste der Webseite offen (nichts verworfen)", offen_vorher == 64, str(offen_vorher))

        print("\nB3 Wiederanlauf: automatischer Abgleich nach dem Neustart")
        p = lt.starten(HIER, DATEN, umgebung)
        ok = warte_bis(lambda: not WEB.offen(), 120)
        melde("B3a", "Nach dem Neustart alle offenen Sendungen nachgeladen und bestätigt", ok, f"offen: {len(WEB.offen())}")
        fehlend = [n for n in ausfall if not sql("SELECT 1 FROM kb_bestellungen WHERE fremd_id=?", str(n))]
        melde("B3b", "Alle 61 im Ausfall angelegten Bestellungen vorhanden", not fehlend, str(fehlend[:5]))
        doppelt = sql("SELECT quelle, fremd_id, COUNT(*) FROM kb_bestellungen GROUP BY quelle, fremd_id HAVING COUNT(*)>1")
        melde("B3c", "Keine doppelten Bestellungen", not doppelt, str(doppelt[:3]))
        melde("B3d", "Bearbeitete Bestellung nicht überschrieben",
              sql("SELECT kunde_name FROM kb_bestellungen WHERE id=?", geschuetzt)[0][0] != "ÜBERSCHRIEBEN")
        z = sql("SELECT abholdatum, summe FROM kb_bestellungen WHERE quelle='reservierung' AND fremd_id=?", str(normal[3]))
        melde("B3d2", "Während des Ausfalls geänderte Bestellung aktualisiert (neuer Termin, neue Summe), nicht doppelt", z == [(neuer_tag, 155.0)], str(z))
        melde("B3e", "Bewusst gelöschte Bestellung nicht wieder angelegt", not sql("SELECT 1 FROM kb_bestellungen WHERE fremd_id=?", str(normal[1])))
        voll = sql("SELECT kunde_name, kunde_email, kunde_telefon, kunde_adresse, abholdatum, abholzeit, summe, zahlart, kundennotiz, bestellt_am FROM kb_bestellungen WHERE fremd_id=?", str(ausfall[0]))[0]
        quelle_d = bestellung(ausfall[0], "2000-01-01 00:00:00", "torte")
        posten = sql("SELECT produkt, variante, menge, einzelpreis, gesamtpreis FROM kb_posten WHERE bestellung_id=(SELECT id FROM kb_bestellungen WHERE fremd_id=?)", str(ausfall[0]))
        melde("B3f", "Kunden-, Produkt-, Preis-, Termin- und Bestelldaten vollständig übernommen",
              voll[0] == quelle_d["kunde_name"] and voll[1] and voll[2] and voll[3] and voll[4] and voll[5] == "14:00" and abs(voll[6] - 45.5) < 0.001
              and voll[7] and voll[8] == "ohne Nüsse" and posten and posten[0][0] == "Eistorte Erdbeere" and posten[0][1] == "20 cm" and abs(posten[0][4] - 45.5) < 0.001, str(voll))
        quellen = {r[0] for r in sql("SELECT DISTINCT quelle FROM kb_bestellungen")}
        melde("B3g", "Alle Bestellarten (Shop, Vitrine, Tonne, künftige Art) übernommen", {"webshop", "reservierung", "eistonne", "eisbecher_catering"} <= quellen, str(quellen))
        melde("B3h", "Bestellbestätigung (PDF) mit übernommen",
              sql("SELECT COUNT(*) FROM kb_dokumente WHERE bestellung_id=(SELECT id FROM kb_bestellungen WHERE fremd_id=?)", str(mit_pdf["fremd_id"]))[0][0] == 1)
        melde("B3i", "Nachgeladene im Auftragsverlauf vermerkt",
              sql("SELECT COUNT(*) FROM kb_verlauf WHERE art='nachgeladen'")[0][0] >= 61)
        warte_bis(lambda: not sql("SELECT 1 FROM kb_abgleich_laeufe WHERE status='laeuft'"), 120)
        laeufe = sql("SELECT art, status, neu FROM kb_abgleich_laeufe ORDER BY id")
        melde("B3j", "Lauf nach Neustart protokolliert (Art 'neustart', erfolgreich)", laeufe and laeufe[0][0] == "neustart" and laeufe[0][1] == "erfolgreich", str(laeufe[:3]))
        melde("B3k", "Keine Mail an Kunden (Testmodus: Mail-Ausgang leer)",
              not sql("SELECT name FROM sqlite_master WHERE name='mail_ausgang'") or sql("SELECT COUNT(*) FROM mail_ausgang")[0][0] == 0)

        print("\nB4 Knopf „Bestellungen abgleichen“")
        st, liste, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("B4a", "Knopf in der Bestellübersicht", st == 200 and "Bestellungen abgleichen" in liste and "/admin/kundenbestellungen/abgleich" in liste)
        st, seite, _ = lt.ruf("/admin/kundenbestellungen/abgleich", cookie=admin)
        melde("B4b", "Seite mit Zeitraum, Bestellarten und letzter Synchronisierung", st == 200 and 'type="date"' in seite and "Eispralinen" in seite
              and "Hochzeitseistorten" in seite and "Eisbecher-Catering" in seite and "Letzte erfolgreiche Synchronisierung" in seite and "noch nie" not in seite)
        warte_bis(lambda: not sql("SELECT 1 FROM kb_abgleich_laeufe WHERE status='laeuft'"), 120)
        _, seite, _ = lt.ruf("/admin/kundenbestellungen/abgleich", cookie=admin)
        daten_ = {"von": (jetzt - timedelta(days=2)).date().isoformat(), "bis": jetzt.date().isoformat(), "op_merkmal": lt.merkmal(seite)}
        for a in ("eistorte", "eispraline", "hochzeitstorte", "eisvitrine", "eistonne", "weitere", "eisbecher_catering"):
            daten_["art_" + a] = "1"
        st, _, k = lt.ruf("/admin/kundenbestellungen/abgleich", daten_, cookie=admin)
        ziel = k.get("Location", "")
        lauf = re.search(r"lauf=(\d+)", ziel)
        melde("B4c", "Abgleich gestartet (läuft nebenher)", st in (302, 303) and lauf, ziel)
        warte_bis(lambda: sql("SELECT status FROM kb_abgleich_laeufe WHERE id=?", int(lauf.group(1)))[0][0] != "laeuft", 60)
        z = sql("SELECT status, neu, vorhanden, geloescht, fehlgeschlagen FROM kb_abgleich_laeufe WHERE id=?", int(lauf.group(1)))[0]
        melde("B4d", "Ergebnis: 0 neu, alle vorhanden, gelöschte erkannt, 0 fehlgeschlagen", z[0] == "erfolgreich" and z[1] == 0 and z[2] >= 61 and z[3] == 1 and z[4] == 0, str(z))
        st, seite, _ = lt.ruf(f"/admin/kundenbestellungen/abgleich?lauf={lauf.group(1)}", cookie=admin)
        melde("B4e", "Ergebnisanzeige mit allen vier Angaben", st == 200 and "neu übernommen" in seite and "bereits vorhanden" in seite and "fehlgeschlagen" in seite
              and "Letzte erfolgreiche Synchronisierung" in seite)
        # nur Eistonnen
        sql_schreiben("DELETE FROM kb_posten WHERE bestellung_id IN (SELECT id FROM kb_bestellungen WHERE quelle IN ('eistonne','webshop') AND fremd_id IN (?,?))", str(ausfall[4]), str(ausfall[0]))
        sql_schreiben("DELETE FROM kb_bestellungen WHERE quelle IN ('eistonne','webshop') AND fremd_id IN (?,?)", str(ausfall[4]), str(ausfall[0]))   # simuliert verlorene Bestellungen (nicht gelöscht)
        warte_bis(lambda: not sql("SELECT 1 FROM kb_abgleich_laeufe WHERE status='laeuft'"), 120)
        _, seite, _ = lt.ruf("/admin/kundenbestellungen/abgleich", cookie=admin)
        st, _, k = lt.ruf("/admin/kundenbestellungen/abgleich", {"von": daten_["von"], "bis": daten_["bis"], "art_eistonne": "1", "op_merkmal": lt.merkmal(seite)}, cookie=admin)
        lauf2 = int(re.search(r"lauf=(\d+)", k.get("Location", "")).group(1))
        warte_bis(lambda: sql("SELECT status FROM kb_abgleich_laeufe WHERE id=?", lauf2)[0][0] != "laeuft", 60)
        z = sql("SELECT status, neu FROM kb_abgleich_laeufe WHERE id=?", lauf2)[0]
        # (Die fehlende Torte darf danach der automatische Abgleich holen – entscheidend ist, dass DIESER Lauf genau eine Bestellung, die Eistonne, anlegte.)
        melde("B4f", "Auswahl nur Eistonnen holt nur die fehlende Eistonne", z == ("erfolgreich", 1) and sql("SELECT 1 FROM kb_bestellungen WHERE fremd_id=?", str(ausfall[4])), str(z))
        # ohne Recht
        st, _, _ = lt.ruf("/admin/kundenbestellungen/abgleich")
        melde("B4g", "Ohne Anmeldung kein Zugriff", st in (302, 303, 401, 403))

        print("\nB5 Schutz der Schnittstelle")
        vorher = WEB.unterschrift_falsch
        os.environ["WEBSHOP_SECRET"] = "falscher-schluessel"
        import bestellabgleich as abg
        os.environ["WORDPRESS_ABGLEICH_URL"] = umgebung["WORDPRESS_ABGLEICH_URL"]
        try:
            abg._anfrage("GET", "status")
            falsch_ok = False
        except abg.AbgleichFehler:
            falsch_ok = True
        melde("B5a", "Anfrage mit falschem Schlüssel wird von der Webseite abgewiesen", falsch_ok and WEB.unterschrift_falsch == vorher + 1)
        os.environ["WEBSHOP_SECRET"] = GEHEIM
        # Antwort mit falscher Unterschrift (vorgetäuschte Webseite) wird abgelehnt
        echte = WebHandler._antwort

        def gefaelscht(self, methode):
            n = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(n) if n else b""
            inhalt = b'{"ok": true, "eintraege": []}'
            self.send_response(200); self.send_header("X-OP-Signatur", "0" * 64); self.send_header("Content-Length", str(len(inhalt))); self.end_headers(); self.wfile.write(inhalt)
        WebHandler._antwort = gefaelscht
        try:
            abg._anfrage("GET", "status")
            melde("B5b", "Gefälschte Antwort wird abgelehnt", False)
        except abg.AbgleichFehler as f:
            melde("B5b", "Gefälschte Antwort wird abgelehnt", "unterschrieben" in str(f))
        WebHandler._antwort = echte
        st = urlopen_status(lt.BASIS + "/api/webshop-bestellung", b'{"fremd_id":"X"}', {"X-OP-Signatur": "0" * 64})
        melde("B5c", "Direkte Übergabe ohne gültige Unterschrift abgewiesen (401)", st == 401)
        log = open(os.path.join(DATEN, "..", "op-bestellabgleich-server.log")).read() if os.path.exists(os.path.join(DATEN, "..", "op-bestellabgleich-server.log")) else ""
        melde("B5d", "Kein Kundenname im Serverprotokoll", "Kundin 10" not in log)

        print("\nB6 Eingangspuffer bei gesperrter Datenbank")
        nr += 1
        gesperrt = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=5, isolation_level=None)
        gesperrt.execute("BEGIN EXCLUSIVE")
        t0 = time.time()
        WEB.bestellung(bestellung(nr, jetzt.isoformat(sep=" "), "praline"), zentrale)
        dauer = time.time() - t0
        puffer = os.listdir(os.path.join(DATEN, "eingang"))
        gesperrt.execute("ROLLBACK"); gesperrt.close()
        melde("B6a", "Sendung bei gesperrter Datenbank dauerhaft zwischengespeichert (Datei, nur Dienst lesbar)",
              len(puffer) == 1 and oct(os.stat(os.path.join(DATEN, "eingang", puffer[0])).st_mode)[-3:] == "600", f"{puffer} {dauer:.0f}s")
        ok = warte_bis(lambda: sql("SELECT 1 FROM kb_bestellungen WHERE fremd_id=?", str(nr)) and not os.listdir(os.path.join(DATEN, "eingang")), 60)
        melde("B6b", "Zwischengespeicherte Bestellung automatisch übernommen, Puffer leer", ok)
        warte_bis(lambda: not WEB.offen(), 60)
        melde("B6c", "Webseite hat die Bestellung inzwischen bestätigt bekommen, keine Dublette",
              not WEB.offen() and sql("SELECT COUNT(*) FROM kb_bestellungen WHERE fremd_id=?", str(nr))[0][0] == 1)

        # Zwischengespeicherte ältere Fassung darf eine neuere, direkt übertragene nicht überschreiben
        alt = bestellung(nr, jetzt.isoformat(sep=" "), "praline"); alt["kundennotiz"] = "ALTE FASSUNG"
        roh = json.dumps(alt, ensure_ascii=False).encode()
        neu = dict(alt, kundennotiz="NEUE FASSUNG")
        vor = (datetime.now() - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        WEB.bestellung(neu, zentrale)
        ziel = os.path.join(DATEN, "eingang", "1-test.json")
        with open(ziel + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"signatur": hmac.new(GEHEIM.encode(), roh, hashlib.sha256).hexdigest(), "rohdaten": roh.decode(), "empfangen": vor, "empfangen_uhr": vor, "versuche": 0}, f)
        os.replace(ziel + ".tmp", ziel)
        ok = warte_bis(lambda: not os.path.exists(ziel), 60)
        z = sql("SELECT kundennotiz FROM kb_bestellungen WHERE fremd_id=?", str(nr))
        melde("B6d", "Ältere zwischengespeicherte Fassung überschreibt die neuere nicht", ok and z == [("NEUE FASSUNG",)], str(z))

        print(f"\nB7 Belastung: {MENGE} Bestellungen, Webseite liefert, Zentrale war aus")
        p.send_signal(signal.SIGKILL); p.wait(timeout=30)
        for i in range(MENGE):
            nr += 1
            d = bestellung(nr, (jetzt - timedelta(minutes=MENGE - i)).isoformat(sep=" "), ARTEN[i % len(ARTEN)])
            WEB.zeile += 1
            WEB.ausgang[(d["quelle"], d["fremd_id"])] = {"daten": d, "status": "offen", "zeile": WEB.zeile, "datum": d["bestellt_am"]}
        t0 = time.time()
        p = lt.starten(HIER, DATEN, umgebung)
        ok = warte_bis(lambda: not WEB.offen(), 1800)
        dauer = time.time() - t0
        spitze = rss_kb(p.pid)
        melde("B7a", f"{MENGE} Bestellungen nach Neustart nachgeladen", ok, f"offen {len(WEB.offen())}")
        melde("B7b", f"Dauer {dauer:.0f} s, Speicherspitze des Dienstes {spitze / 1024:.0f} MiB (< 400 MiB)", 0 < spitze < 400 * 1024, f"{spitze} kB")
        doppelt = sql("SELECT quelle, fremd_id, COUNT(*) FROM kb_bestellungen GROUP BY quelle, fremd_id HAVING COUNT(*)>1")
        melde("B7c", "Auch unter Last keine Dublette", not doppelt)
        st, _, _ = lt.ruf("/admin/kundenbestellungen", cookie=admin)
        melde("B7d", "Bestellübersicht lädt danach", st == 200)

        print("\nB8 Webseite nicht erreichbar: Wartezeit wächst, kein Dauerfeuer")
        WEB.erreichbar = False
        vorher = WEB.anfragen
        time.sleep(30)
        z = sql("SELECT fehlversuche, naechster_versuch FROM kb_abgleich_zustand")[0]
        melde("B8a", "Fehlversuch gezählt, nächster Versuch erst später", z[0] >= 1 and z[1], str(z))
        melde("B8b", "In 30 Sekunden höchstens ein Versuch", WEB.anfragen - vorher <= 1, str(WEB.anfragen - vorher))
        WEB.erreichbar = True
    finally:
        try:
            p.send_signal(signal.SIGTERM); p.wait(timeout=30)
        except Exception:
            pass
        server.shutdown()
    print(f"\n{sum(ERG)} von {len(ERG)} Prüfungen bestanden.")
    sys.exit(0 if all(ERG) else 1)


def sql_schreiben(abfrage, *par):
    con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=60)
    try:
        con.execute(abfrage, par)
        con.commit()
    finally:
        con.close()


def urlopen_status(url, daten, kopf):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=daten, headers=dict({"Content-Type": "application/json"}, **kopf)), timeout=20) as a:
            return a.status
    except urllib.error.HTTPError as f:
        return f.code


if __name__ == "__main__":
    main()
