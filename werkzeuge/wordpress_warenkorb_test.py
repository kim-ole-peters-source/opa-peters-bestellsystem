#!/usr/bin/env python3
"""Warenkorb mit Abholtermin: echter Browser, echte MariaDB (Sperren, Transaktionen, gleichzeitige Käufer), WooCommerce nachgebaut.

Braucht mariadbd, mariadb-install-db, PHP mit mysqli und Playwright. Nur künstliche Daten in einer Wegwerf-Datenbank. Optional: --fotos ORDNER, --teil kern oder --teil browser (mit verschiedenen PRUEFPORT gleichzeitig möglich)
"""
import argparse
import http.cookiejar
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

HIER = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PRUEFPORT", 8794))
BASIS = f"http://127.0.0.1:{PORT}"
OK = N = 0
TORTE, TORTE2, BOX = (500, 5001), (510, 5101), (600, 0)


def pruefe(nr, text, b, d=""):
    global OK, N
    N += 1
    OK += bool(b)
    print(f"  {'OK    ' if b else 'FEHLER'} {nr} {text}" + ("" if b else f"  [{str(d)[:900]}]"))


def tag(n):
    return (datetime.now(ZoneInfo("Europe/Berlin")).date() + timedelta(days=n)).isoformat()


def deutsch(t):
    return f"{t[8:]}.{t[5:7]}.{t[:4]}"


def regel(typ, art, menge=None, produkt=None, von="", bis="", vorlauf=None, uhrzeit=None):
    return {"typ": typ, "art": art, "produkt_id": produkt, "von": von, "bis": bis, "menge": menge, "vorlauf_tage": vorlauf, "uhrzeit": uhrzeit}


def lage(**neu):
    produkt = lambda i, wp, art, stueck, var: {"id": i, "wp_id": wp, "art": art, "name": f"Produkt {i}", "vorlauf_tage": None, "stueck": stueck, "varianten": [{"wp_id": v, "stueck": None} for v in var]}  # noqa: E731
    daten = {"produktionstage": [], "vorlauf": {"torte": 2, "praline": 2}, "max_tage_voraus": 60, "ausnahmen": {a: {"frei": [], "zusatz": []} for a in ("torte", "praline")},
             "sperren": [{"datum": tag(6), "art": ""}], "tagesregeln": [regel("menge", "torte", 10), regel("menge", "torte", 5, 1), regel("menge", "praline", 100)],
             "produkte": [produkt(1, 500, "torte", None, (5001, 5002, 5003)), produkt(2, 510, "torte", None, (5101, 5102, 5103)), produkt(3, 600, "praline", 24, ())], "aktionen": [],
             "rabatte": [{"id": 1, "bezeichnung": "", "art": "torte", "produkte": [], "einheit": "stueck", "ab_menge": 5, "prozent": 5.0, "von": "", "bis": ""}]}
    daten.update(neu.pop("regeln", {}))
    return {"optionen": {"opw_modus": "alle", "opw_mehrere_tage": "0", **neu.pop("optionen", {})}, "wp_sperren": tag(7) + "\n", "alter": 60, "daten": daten, **neu}


class Kunde:
    def __init__(self):
        self.o = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def ruf(self, weg, daten=None, kopf=True):
        a = urllib.request.Request(BASIS + weg, urllib.parse.urlencode(daten or {}).encode(), {"X-OPW": "1"} if kopf else {})
        try:
            with self.o.open(a, timeout=60) as r:
                t = r.read().decode()
        except urllib.error.HTTPError as e:
            return {"status": e.code}
        try:
            return json.loads(t)
        except ValueError:
            return {"seite": t}

    def rein(self, was, menge=1):
        self.ruf(f"/rein?p={was[0]}&m={menge}" + (f"&v={was[1]}" if was[1] else ""))
        return self

    def tut(self, was, **d):
        return self.ruf("/?wc-ajax=opw_" + was, d)

    def bestellen(self):
        return self.ruf("/bestellen")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--fotos")
    a.add_argument("--teil", choices=("kern", "browser"))
    a = a.parse_args()
    ordner = tempfile.mkdtemp(prefix="opw")
    sockel, db = ordner + "/db.sock", ordner + "/db"
    os.makedirs(ordner + "/sitzung")
    ich = subprocess.run(["id", "-un"], capture_output=True, text=True).stdout.strip()
    subprocess.run(["mariadb-install-db", "--no-defaults", "--datadir=" + db, "--auth-root-authentication-method=normal", "--user=" + ich], check=True, capture_output=True)
    maria = subprocess.Popen([shutil.which("mariadbd") or "/usr/sbin/mariadbd", "--no-defaults", "--datadir=" + db, "--socket=" + sockel, "--skip-networking", "--user=" + ich, "--pid-file=" + ordner + "/pid"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def sql(s, datenbank="opw"):
        r = subprocess.run(["mariadb", "--no-defaults", "-uroot", "--socket=" + sockel, "-N", "-B", datenbank, "-e", s], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr)
        return [z.split("\t") for z in r.stdout.splitlines()]

    def setze(**k):
        with open(ordner + "/neu", "w") as f:
            json.dump(lage(**k), f)
        os.replace(ordner + "/neu", ordner + "/lage.json")

    def leeren():
        sql("DELETE FROM t_opr2_allocations; DELETE FROM t_bestellungen")
        setze()

    def belegung(bereich="opw_produkt"):
        return {(int(r), t): int(n) for r, t, n in sql(f"SELECT resource_id,booking_date,COUNT(*) FROM t_opr2_allocations WHERE scope='{bereich}' AND status='confirmed' GROUP BY 1,2")}
    vormerkungen = lambda: int(sql("SELECT COUNT(*) FROM t_opr2_allocations WHERE status='pending'")[0][0])  # noqa: E731
    php = None
    try:
        for i in range(100):
            try:
                sql("CREATE DATABASE opw", "mysql")
                break
            except RuntimeError:
                time.sleep(0.2)
        sql("""CREATE TABLE t_opr2_allocations (id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY, scope VARCHAR(24) NOT NULL, resource_id BIGINT UNSIGNED NOT NULL, booking_date DATE NOT NULL, slot_no INT UNSIGNED NOT NULL,
            token VARCHAR(64) NOT NULL, reservation_id BIGINT UNSIGNED NULL, order_id BIGINT UNSIGNED NULL, status VARCHAR(20) NOT NULL DEFAULT 'pending', expires_at DATETIME NULL, created_at DATETIME NOT NULL,
            UNIQUE KEY resource_slot (scope,resource_id,booking_date,slot_no), KEY token (token), KEY reservation_id (reservation_id), KEY order_id (order_id), KEY status_expiry (status,expires_at)) ENGINE=InnoDB;
            CREATE TABLE t_optionen (k VARCHAR(191) PRIMARY KEY, v TEXT) ENGINE=InnoDB; CREATE TABLE t_bestellungen (id BIGINT AUTO_INCREMENT PRIMARY KEY, stand VARCHAR(20)) ENGINE=InnoDB""")
        setze()
        php = subprocess.Popen(["php", "-S", f"127.0.0.1:{PORT}", os.path.join(HIER, "wordpress_warenkorb_seite.php")], stdout=subprocess.DEVNULL, stderr=open(ordner + "/php.log", "w"),
                               env={**os.environ, "ORDNER": ordner, "SOCKET": sockel, "PHP_CLI_SERVER_WORKERS": "24"})
        for _ in range(50):
            try:
                Kunde().ruf("/korb.css")
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        if a.teil != "browser":
            pruefungen(a, setze, leeren, belegung, vormerkungen, sql, ordner)
        if a.teil != "kern":
            oberflaeche(a, setze, leeren, belegung)
        fehler = [z for z in open(ordner + "/php.log") if "Warning" in z or "Fatal" in z or "Notice" in z or "Deprecated" in z]
        pruefe("Z1", "keine PHP-Warnung im ganzen Lauf", not fehler, fehler[:5])
    finally:
        if php:
            php.terminate()
        maria.terminate()
        maria.wait(30)
        shutil.rmtree(ordner, ignore_errors=True)
    print(f"\n{OK}/{N} bestanden")
    raise SystemExit(OK != N)


def pruefungen(a, setze, leeren, belegung, vormerkungen, sql, ordner):
    print("Schalter")
    setze(optionen={"opw_modus": "aus"})
    k = Kunde()
    s = k.ruf("/kasse/")["seite"]
    pruefe("S1", "ab Werk aus: bisheriges Kassenfeld bleibt, kein neuer Warenkorb", "ALTES FELD" in s and "data-opw " not in s, s[-300:])
    pruefe("S2", "aus: bisherige Prüfung bleibt zuständig", k.rein(TORTE).bestellen() == {"fehler": ["ALTE PRUEFUNG"]})
    setze(optionen={"opw_modus": "verwalter"})
    pruefe("S3", "Vorschau: Kunden sehen weiter die bisherige Kasse", "ALTES FELD" in Kunde().ruf("/kasse/")["seite"])
    setze(daten=None)
    pruefe("S4", "eingeschaltet, aber ohne Regeln der Zentrale: bisherige Kasse", "ALTES FELD" in Kunde().ruf("/kasse/")["seite"])
    leeren()
    s = Kunde().rein(TORTE).ruf("/kasse/")["seite"]
    pruefe("S5", "eingeschaltet: nur noch ein Terminfeld", "ALTES FELD" not in s and "Abholung in Schwarzenbek" in s)
    pruefe("S6", "Kasse über die Schnittstelle gesperrt", Kunde().ruf("/api") == {"gesperrt": True})
    pruefe("S7", "Aufruf ohne eigene Kopfzeile abgelehnt", Kunde().ruf("/?wc-ajax=opw_stand", {}, False) == {"status": 403})

    print("Termin")
    k = Kunde().rein(TORTE)
    s = k.tut("stand")
    pruefe("T1", "ohne Abholtag nicht bereit, Bestellen abgelehnt", not s["bereit"] and "Abholtag wählen" in k.bestellen()["fehler"][0], s)
    pruefe("T2", "Einlegen und Ansehen belegt nichts", sql("SELECT COUNT(*) FROM t_opr2_allocations") == [["0"]])
    for nr, t, wort in (("T3", 1, "Vorlaufzeit"), ("T4", 6, "keine Abholung"), ("T5", 7, "keine Abholung"), ("T6", 61, "Zukunft")):
        s = k.tut("termin", tag=tag(t))
        pruefe(nr, f"Tag +{t} abgelehnt mit Grund und nächstem freien Tag" + (" (nur in WordPress gesperrt)" if t == 7 else ""), wort in s["meldung"] and deutsch(tag(2)) in s["meldung"] and not s["bereit"], s["meldung"])
    s = k.tut("termin", tag="2026-02-31")
    pruefe("T7", "unmögliches Datum abgelehnt", "Ungültiges Datum" in s["meldung"], s["meldung"])
    s = k.tut("termin", tag=tag(3))
    pruefe("T8", "gültiger Tag übernommen, bereit", s["bereit"] and s["tage"] == [deutsch(tag(3))] and s["zeilen"][0]["tag"] == tag(3), s)
    s = k.rein(TORTE2).tut("stand")
    pruefe("T9", "weitere Artikel übernehmen den Abholtag", [z["tag"] for z in s["zeilen"]] == [tag(3)] * 2 and s["bereit"], s)
    t = k.tut("tage", monat=tag(6)[:7])["tage"]
    pruefe("T10", "Kalender sperrt Sperrtage", t[tag(6)] != "" and (tag(7) not in t or t[tag(7)] != ""), t)
    k.tut("termin", tag=tag(40))
    m = k.tut("tage")["monat"]
    k.tut("termin", tag="")
    pruefe("T11", "Kalender öffnet beim gewählten, sonst beim nächsten freien Tag", m == tag(40)[:7] and k.tut("tage")["monat"] == tag(2)[:7], m)
    k.tut("termin", tag=tag(3))

    print("Positionen, Rabatt")
    s = k.tut("stand")
    s = k.tut("aendern", key=s["zeilen"][0]["key"], variante=5002)
    pruefe("P1", "Größe wechseln ändert nur diese Zeile, Reihenfolge und Tag bleiben", [z["variante"] for z in s["zeilen"]] == [5002, 5101] and s["zeilen"][0]["tag"] == tag(3) and s["summe"] == "80,00 €", s)
    s = k.tut("aendern", key=s["zeilen"][0]["key"], variante=5101)
    pruefe("P2", "Größe eines anderen Produkts abgelehnt", "nicht verfügbar" in s["meldung"] and s["zeilen"][0]["variante"] == 5002)
    s = k.tut("aendern", key=s["zeilen"][0]["key"], menge="-1")
    pruefe("P3", "ungültige Menge abgelehnt", "gültige Menge" in s["meldung"] and s["zeilen"][0]["menge"] == 1)
    s = k.tut("aendern", key=s["zeilen"][0]["key"], menge=4)
    pruefe("P4", "ab 5 Torten 5 % Rabatt auf den Bruttopreis", s["rabatt"] == "-10,75 €" and s["summe"] == "204,25 €", (s["rabatt"], s["summe"]))
    s = k.tut("aendern", key=s["zeilen"][0]["key"], menge=3)
    pruefe("P5", "unter der Schwelle kein Rabatt, aber Hinweis", s["rabatt"] == "" and s["hinweis"] == "Noch 1 Stück bis 5 % Mengenrabatt.", (s["rabatt"], s["hinweis"]))
    s = k.tut("aendern", key=s["zeilen"][0]["key"], menge=6)
    pruefe("P6", "Tagesmenge überschritten: Zeile markiert, Grund genannt, nicht bereit", not s["bereit"] and "nicht mehr verfügbar" in s["zeilen"][0]["fehler"] and s["zeilen"][1]["fehler"] == "", s)
    s = k.tut("aendern", key=s["zeilen"][0]["key"], menge=0)
    pruefe("P7", "Entfernen nimmt nur diese Zeile heraus", [z["variante"] for z in s["zeilen"]] == [5101])
    s = Kunde().rein((700, 0)).tut("stand")
    pruefe("P8", "der Zentrale unbekanntes Produkt wird nicht verkauft", not s["bereit"] and "nicht online bestellt" in s["zeilen"][0]["fehler"], s)

    print("Abschluss")
    leeren()
    k = Kunde().rein(TORTE, 2).rein(BOX, 2)
    k.tut("termin", tag=tag(4))
    b = k.bestellen()
    pruefe("A1", "Bestellung mit Abholtag im Kopf, im alten Feld und je Position", b.get("bestellung") and b["kopf"]["_opr2_pickup_date"] == tag(4) == b["feld"] and [p["Abholung"] for p in b["positionen"]] == [deutsch(tag(4))] * 2, b)
    pruefe("A2", "Produktnummer der Zentrale und Stück je Einheit mitgegeben", [(p["_op_produkt_id"], p["_op_stueck_je"]) for p in b["positionen"]] == [(1, 1), (3, 24)], b)
    pruefe("A3", "Belegung in Stück, für Produkt und Gruppe", belegung() == {(1, tag(4)): 2, (3, tag(4)): 48} and belegung("opw_gruppe") == {(1, tag(4)): 2, (2, tag(4)): 48}, (belegung(), belegung("opw_gruppe")))
    pruefe("A4", "danach leerer Warenkorb, kein alter Wunschtag", k.tut("stand")["wunschtag"] == "" and k.tut("stand")["anzahl"] == 0)
    sql(f"INSERT INTO t_opr2_allocations (scope,resource_id,booking_date,slot_no,token,status,created_at) VALUES ('device',1,'{tag(4)}',1,'vitrine','confirmed',NOW())")
    Kunde().ruf(f"/storno?id={b['bestellung']}")
    pruefe("A5", "Storno gibt alle Plätze frei, Vitrinenreservierung unberührt", sql("SELECT scope FROM t_opr2_allocations") == [["device"]], sql("SELECT scope FROM t_opr2_allocations"))
    leeren()
    k = Kunde().rein(TORTE, 2)
    k.tut("termin", tag=tag(3))
    setze(stoerung=1)
    b = k.bestellen()
    pruefe("A6", "Vormerkung zwischendurch verloren: keine Zusage, nichts bleibt belegt, Notiz am Auftrag", "nicht bestätigt" in b["fehler"][0] and "Nicht bestätigt" in b["notiz"] and sql("SELECT COUNT(*) FROM t_opr2_allocations") == [["0"]] and sql("SELECT stand FROM t_bestellungen") == [["offen"]], b)
    setze()
    pruefe("A7", "danach klappt derselbe Warenkorb", "bestellung" in k.bestellen())
    k = Kunde().rein(TORTE)
    k.tut("termin", tag=tag(3))
    setze(alter=4 * 86400)
    pruefe("A8", "Regelstand älter als 3 Tage: kein Abschluss, Warenkorb bleibt", "nicht sicher geprüft" in k.bestellen()["fehler"][0] and k.tut("stand")["anzahl"] == 1)
    setze(regeln={"sperren": [{"datum": tag(3), "art": "torte"}]})
    f = k.bestellen()["fehler"][0]
    pruefe("A9", "Tag nach der Auswahl gesperrt: Ablehnung mit nächstem freien Tag", "keine Abholung" in f and deutsch(tag(2)) in f, f)

    print("Übersicht: frühester Abholtag und Wunschtermin")
    leeren()
    produkte = lage()["daten"]["produkte"]
    produkte[2]["vorlauf_tage"] = 5
    zwei = {"produkte": produkte, "aktionen": []}
    setze(regeln=zwei)
    k = Kunde()
    u = k.tut("uebersicht")
    pruefe("U1", "zwei Vorläufe: jedes Produkt mit eigenem frühesten Tag, unbekanntes fehlt", u["frueh"] == {"500": tag(2), "510": tag(2), "600": tag(5)} and u["wunsch"] == "" and (u["von"], u["bis"]) == (tag(1), tag(60)), u)
    pruefe("U2", "reines Ansehen legt keine Besuchersitzung an und belegt nichts", not [f for f in os.listdir(ordner) if f == "s_" + next(c.value for c in k.o.handlers[[type(h).__name__ for h in k.o.handlers].index("HTTPCookieProcessor")].cookiejar)] and sql("SELECT COUNT(*) FROM t_opr2_allocations") == [["0"]])
    for i in range(5):
        sql(f"INSERT INTO t_opr2_allocations (scope,resource_id,booking_date,slot_no,token,status,created_at) VALUES ('opw_produkt',1,'{tag(2)}',{i + 1},'x','confirmed',NOW())")
    pruefe("U3", "ausverkaufter Tag wird übersprungen, nur für dieses Produkt", k.tut("uebersicht")["frueh"] == {"500": tag(3), "510": tag(2), "600": tag(5)}, k.tut("uebersicht"))
    u = k.tut("uebersicht", setzen=1, tag=tag(2))
    pruefe("U4", "Wunschtermin gesetzt, zeigt was an dem Tag geht, bleibt auch ohne Warenkorb gemerkt", u["wunsch"] == tag(2) and u["frei"] == [510] and k.tut("uebersicht")["wunsch"] == tag(2), u)
    for nr, t, name in (("U5", tag(6), "Sperrtag"), ("U6", tag(0), "heute"), ("U7", tag(61), "zu weit"), ("U8", "2026-02-31", "unmögliches Datum"), ("U9", "morgen", "Unsinn")):
        u = k.tut("uebersicht", setzen=1, tag=t)
        pruefe(nr, f"{name}: abgelehnt mit frühestem Tag, alter Wunsch bleibt", u["wunsch"] == tag(2) and deutsch(tag(2)) in u["meldung"], u)
    k.tut("uebersicht", setzen=1, tag=tag(4))
    s = k.rein(TORTE).tut("stand")
    pruefe("U10", "eingelegtes Produkt übernimmt den Wunschtermin", s["zeilen"][0]["tag"] == tag(4) and s["bereit"], s)
    u = k.tut("uebersicht", setzen=1, tag=tag(8))
    pruefe("U11", "Ändern in der Übersicht gilt auch für den Warenkorb und wird gesagt", k.tut("stand")["zeilen"][0]["tag"] == tag(8) and "auch für deinen Warenkorb" in u["meldung"], u)
    u = k.tut("uebersicht", setzen=1, tag=tag(2))
    pruefe("U12", "geht der Warenkorb an dem Tag nicht, ändert sich nichts, mit Grund", u["wunsch"] == tag(8) and k.tut("stand")["zeilen"][0]["tag"] == tag(8) and "bleibt unverändert" in u["meldung"] and deutsch(tag(3)) in u["meldung"], u)
    setze(regeln=zwei, optionen={"opw_mehrere_tage": "1"})
    s = k.rein(TORTE2).tut("stand")
    s = k.tut("termin", tag=tag(9), key=s["zeilen"][1]["key"])
    k.tut("uebersicht", setzen=1, tag=tag(5))
    s1 = [z["tag"] for z in k.tut("stand")["zeilen"]]
    u = k.tut("uebersicht", setzen=1, tag="")
    s2 = [z["tag"] for z in k.tut("stand")["zeilen"]]
    pruefe("U13", "eigener Tag einer Position übersteht Setzen und Löschen des Wunschtermins", s1 == [tag(5), tag(9)] and s2 == ["", tag(9)] and u["wunsch"] == "" and u["frei"] == [], (s1, s2, u))
    jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
    valentin = {"id": 9, "slug": "valentin", "beschreibung": "", "bild_url": "", "bild_alt": "", "plaetze": ["kategorie"], "name": "Valentin", "produkte": [1], "von": (jetzt - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                "bis": (jetzt + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"), "abhol_von": tag(8), "abhol_bis": tag(9), "vorlauf_tage": None, "uhrzeit": ""}
    setze(regeln={**zwei, "aktionen": [valentin]})
    pruefe("U14", "in der Aktion gilt deren Abholzeitraum, sonst der normale", Kunde().tut("uebersicht", aktion=9)["frueh"] == {"500": tag(8)} and Kunde().tut("uebersicht")["frueh"]["500"] == tag(3))

    print("Mehrere Abholtage")
    leeren()
    setze(optionen={"opw_mehrere_tage": "1"})
    k = Kunde().rein(TORTE).rein(TORTE2)
    s = k.tut("termin", tag=tag(3))
    s = k.tut("termin", tag=tag(9), key=s["zeilen"][1]["key"])
    pruefe("M1", "eine Position auf eigenen Tag gelegt, andere bleibt", [z["tag"] for z in s["zeilen"]] == [tag(3), tag(9)] and s["bereit"], s)
    s = k.tut("termin", tag=tag(4))
    pruefe("M2", "gemeinsamer Tag ändert die eigene Auswahl nicht", [z["tag"] for z in s["zeilen"]] == [tag(4), tag(9)], s)
    setze()
    pruefe("M3", "ohne den Schalter werden zwei Tage in einer Bestellung abgelehnt", any("denselben Abholtag" in f for f in k.bestellen().get("fehler", [])))
    s = k.tut("termin", tag=tag(5))
    pruefe("M4", "gemeinsamer Tag führt sie wieder zusammen", s["tage"] == [deutsch(tag(5))], s)

    print("Aktionen")
    leeren()
    jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
    aktion = {"id": 9, "name": "Valentin", "produkte": [1], "von": (jetzt - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"), "bis": (jetzt + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"), "abhol_von": tag(8), "abhol_bis": tag(9), "vorlauf_tage": None, "uhrzeit": ""}
    setze(regeln={"aktionen": [aktion]})
    k = Kunde()
    k.ruf("/rein?p=500&v=5001&m=1&a=9")
    s = k.tut("termin", tag=tag(3))
    pruefe("N1", "Abholzeitraum der Aktion gilt; nächster freier Tag liegt darin", "Valentin" in s["meldung"] and deutsch(tag(8)) in s["meldung"] and s["zeilen"][0]["aktion"] == "Valentin", s)
    s = k.tut("termin", tag=tag(8))
    setze(regeln={"aktionen": [{**aktion, "bis": (jetzt - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M")}]})
    f = k.bestellen()
    pruefe("N2", "Aktion läuft vor dem Absenden ab: abgelehnt mit klarem Grund", s["bereit"] and "nicht mehr gültig" in f["fehler"][0], (s, f))
    setze(regeln={"aktionen": [aktion]})
    b = k.bestellen()
    pruefe("N3", "laufende Aktion: bestellt, Aktion an der Position vermerkt", b.get("bestellung") and b["positionen"][0]["Aktion"] == "Valentin", b)

    print("Gleichzeitige Käufer")
    leeren()
    kunden = [Kunde().rein(TORTE) for _ in range(12)]
    for k in kunden:
        k.tut("termin", tag=tag(3))
    with ThreadPoolExecutor(24) as t:
        e = list(t.map(Kunde.bestellen, kunden))
        gut = [x for x in e if "bestellung" in x]
        pruefe("G1", "12 gleichzeitig für 5 Plätze: genau 5 Zusagen, nie mehr", len(gut) == 5 and belegung() == {(1, tag(3)): 5} and vormerkungen() == 0, (len(gut), belegung(), vormerkungen(), e))
        pruefe("G2", "die übrigen 7 behalten ihren Warenkorb und bekommen einen Grund", all(x.get("fehler") for x in e if x not in gut) and sum(k.tut("stand")["anzahl"] for k in kunden) == 7, e)
        leeren()
        kunden = [(Kunde().rein(TORTE).rein(TORTE2) if i % 2 else Kunde().rein(TORTE2).rein(TORTE)).rein(BOX) for i in range(12)]
        for k in kunden:
            k.tut("termin", tag=tag(3))
        e = list(t.map(Kunde.bestellen, kunden))
        n = sum("bestellung" in x for x in e)
        voll = (belegung(), belegung("opw_gruppe"))
        pruefe("G3", "gemischte Körbe: ganz oder gar nicht, keine Sperre gegeneinander", 1 <= n <= 4 and voll == ({(1, tag(3)): n, (2, tag(3)): n, (3, tag(3)): 24 * n}, {(1, tag(3)): 2 * n, (2, tag(3)): 24 * n}) and vormerkungen() == 0, (n, voll, vormerkungen(), e))
        leeren()
        k = Kunde().rein(TORTE)
        k.tut("termin", tag=tag(3))
        setze(bremse=300000)
        e = [f.result() for f in [t.submit(k.bestellen) for _ in range(4)]]
        pruefe("G4", "vierfach abgeschickt: eine Bestellung, eine Belegung", sum("bestellung" in x for x in e) == 1 and sql("SELECT COUNT(*) FROM t_bestellungen") == [["1"]] and belegung() == {(1, tag(3)): 1}, (e, belegung()))
        pruefe("G5", "Doppelklick nennt die vorhandene Bestellnummer (oder der Warenkorb ist schon leer)", all("schon bei uns eingegangen" in x["fehler"][0] or x["fehler"][0] == "Leerer Warenkorb" for x in e if "fehler" in x), e)

        viel = {"tagesregeln": [regel("menge", "torte", 500), regel("menge", "torte", 300, 1), regel("menge", "praline", 9000)]}
        gut, schlecht = 0, []
        for _ in range(8):
            leeren()
            setze(regeln=viel)
            kunden = list(t.map(lambda i: (Kunde().rein(TORTE).rein(TORTE2) if i % 2 else Kunde().rein(TORTE2).rein(TORTE)).rein(BOX), range(20)))
            list(t.map(lambda k: k.tut("termin", tag=tag(3)), kunden))
            e = list(t.map(Kunde.bestellen, kunden))
            gut += sum("bestellung" in x for x in e)
            schlecht += [x for x in e if "bestellung" not in x]
            if belegung() != {(1, tag(3)): 20, (2, tag(3)): 20, (3, tag(3)): 480}:
                schlecht.append(belegung())
        verklemmt = os.path.getsize(ordner + "/verklemmt") if os.path.exists(ordner + "/verklemmt") else 0
        print(f"         (Verklemmungen der Datenbank im ganzen Lauf: {verklemmt})")
        pruefe("G6", "160 gemischte Bestellungen bei genug Platz: keine einzige zu Unrecht abgelehnt, Belegung stimmt", gut == 160 and not schlecht and vormerkungen() == 0, (gut, schlecht[:3]))


def uebersicht(a, setze, leeren, br):
    print("Produktübersicht im Browser")
    produkte = lage()["daten"]["produkte"]
    produkte[2]["vorlauf_tage"] = 5
    for p, von in zip(produkte, (4, 8, None)):
        p.update(uebernehmen=True, personen_von=None, personen_bis=None)
        for i, v in enumerate(p["varianten"]):
            v.update(personen_von=von and von + 4 * i, personen_bis=von and von + 4 * i + 3)
    jetzt = datetime.now(ZoneInfo("Europe/Berlin"))
    valentin = {"id": 9, "slug": "valentin", "beschreibung": "", "bild_url": "", "bild_alt": "", "plaetze": ["kategorie"], "name": "Valentin", "produkte": [1], "von": (jetzt - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                "bis": (jetzt + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"), "abhol_von": tag(8), "abhol_bis": tag(9), "vorlauf_tage": None, "uhrzeit": ""}
    for name, breite, hoehe in (("desktop", 1280, 900), ("handy", 390, 800)):
        leeren()
        setze(regeln={"produkte": produkte})
        c = br.new_context(viewport={"width": breite, "height": hoehe}, device_scale_factor=2, locale="de-DE")
        s, fehler = c.new_page(), []
        s.on("pageerror", lambda e: fehler.append(str(e)))
        s.goto(BASIS + "/uebersicht")
        feld, status, sicht = s.get_by_label("Wunschtermin (optional)"), s.locator("[data-opkat-status]"), s.locator(".opkat-kachel:visible h3")
        feld.wait_for()
        fr = s.locator("[data-opkat-frueh]").all_inner_texts()
        pruefe(f"V1 {name}", "ohne Termin alles sichtbar, frühester Tag je Produkt", sicht.all_inner_texts()[1] == "Baklava & <Nuss>" and sicht.count() == 4 and deutsch(tag(2)) in fr[0] and deutsch(tag(5)) in fr[2] and fr[3] == "" and status.inner_text() == "", fr)
        foto(a, s, f"uebersicht-frueh-{name}")
        with s.expect_response("**/?wc-ajax=opw_uebersicht"):
            feld.fill(tag(3))
        s.get_by_text("2 Produkte am").wait_for()
        pruefe(f"V2 {name}", "Wunschtermin blendet aus, was an dem Tag nicht geht, und sagt es", sicht.count() == 2 and deutsch(tag(3)) in status.inner_text() and "ausgeblendet" in status.inner_text(), status.inner_text())
        foto(a, s, f"uebersicht-wunschtermin-{name}")
        s.reload()
        s.get_by_text("2 Produkte am").wait_for()
        pruefe(f"V4 {name}", "nach dem Neuladen noch gemerkt", feld.input_value() == tag(3) and sicht.count() == 2)
        s.locator(".opkat-kachel").first.locator(".opkat-knopf").click()
        pruefe(f"V5 {name}", "Auswahlfenster nennt den Abholtag", deutsch(tag(3)) in s.locator("[data-opkat-terminsatz]").inner_text(), s.locator("[data-opkat-terminsatz]").inner_text())
        s.keyboard.press("Escape")
        s.evaluate("fetch('/rein?p=500&m=1&v=5001').then(()=>window.drin=1)")
        s.wait_for_function("window.drin")
        s.locator("a[href='/warenkorb/']").click()
        s.locator(".opw-tagknopf").click()
        ziel = tag(8)
        s.locator(".opw-tage").wait_for()
        if not s.locator(f"[data-tag='{ziel}']").count():
            s.get_by_label("Nächster Monat").click()
        s.locator(f"[data-tag='{ziel}']").click()
        s.locator(".opw-tagknopf", has_text=deutsch(ziel)).wait_for()
        s.keyboard.press("Escape")
        s.wait_for_function("t=>document.querySelector('[data-opkat-tag]').value===t", arg=ziel)
        pruefe(f"V6 {name}", "im Warenkorb geändert: die Übersicht zieht nach", sicht.count() == 3 and deutsch(ziel) in status.inner_text(), status.inner_text())
        feld.focus()
        feld.fill(tag(6))
        s.get_by_text("keine Abholung möglich").wait_for()
        pruefe(f"V7 {name}", "Sperrtag: Hinweis mit frühestem Tag, Feld springt zurück", feld.input_value() == ziel and deutsch(tag(2)) in status.inner_text(), (feld.input_value(), status.inner_text()))
        feld.fill("0202-05-15")
        s.wait_for_timeout(700)
        ruhig = "Bitte wähle" not in status.inner_text()
        feld.blur()
        pruefe(f"V8 {name}", "Zwischenwerte beim Tippen lösen nichts aus, beim Verlassen Hinweis", ruhig and "Bitte wähle einen Tag zwischen" in status.inner_text() and feld.input_value() == ziel, status.inner_text())
        s.route("**/?wc-ajax=opw_uebersicht", lambda r: r.abort())
        feld.fill(tag(9))
        s.get_by_text("Verbindung wurde unterbrochen").wait_for()
        pruefe(f"V9 {name}", "Verbindungsabbruch: ehrliche Meldung, alter Termin bleibt", feld.input_value() == ziel and sicht.count() == 3)
        s.unroute("**/?wc-ajax=opw_uebersicht")
        s.get_by_role("button", name="Termin löschen").click()
        s.get_by_text("kein Abholtag mehr gewählt").wait_for()
        pruefe(f"V10 {name}", "gelöscht: wieder alles sichtbar", sicht.count() == 4 and feld.input_value() == "" and not s.get_by_role("button", name="Termin löschen").is_visible())
        klein = s.locator(".opkat-filter input:visible, .opkat-filter button:visible").evaluate_all("l=>l.filter(b=>b.getBoundingClientRect().height<44).length")
        pruefe(f"V11 {name}", "nichts ragt seitlich heraus, Tasten hoch genug", s.evaluate("document.documentElement.scrollWidth") <= breite and klein == 0)
        produkte[0]["lebensmittel"] = {"geprueft": True, "zutaten": "Sahne, Nuss <x>\nWaldbeeren", "allergene": ["Milch", "Haselnüsse"], "spuren": ["Soja"]}
        produkte[1]["lebensmittel"] = {"geprueft": False, "zutaten": "ungeprüft", "allergene": [], "spuren": []}
        setze(regeln={"produkte": produkte})
        s.goto(BASIS + "/uebersicht-produkt?p=500")
        i = s.locator(".opkat-info")
        i.get_by_text("Frühestens abholbar").wait_for()
        for t in i.locator("summary").all():
            t.focus()
            s.keyboard.press("Enter")
        t = i.inner_text()
        pruefe(f"W1 {name}", "Produktseite: frühester Tag, Personen, geprüfte Zutaten und Allergene, eigene Texte, per Tastatur aufklappbar",
               all(x in t for x in (deutsch(tag(2)), "15 cm: 4–7 Personen", "Nuss <x>", "Milch, Haselnüsse", "Soja", "<b>transportieren</b>", "Zahlung bei Abholung")) and "Aufbewahrung" not in t and i.locator("details[open]").count() == 4, t)
        foto(a, s, f"produktseite-{name}")
        pruefe(f"W2 {name}", "unbekanntes Produkt: nichts; nichts ragt heraus", s.locator("i").inner_text() == "0" and s.evaluate("document.documentElement.scrollWidth") <= breite)
        s.evaluate("fetch('/?wc-ajax=opw_uebersicht',{method:'POST',headers:{'X-OPW':'1'},body:new URLSearchParams({setzen:'1',tag:'%s'})}).then(()=>window.fertig=1)" % tag(3))
        s.wait_for_function("window.fertig")
        s.goto(BASIS + "/uebersicht-produkt?p=600")
        i.get_by_text("nicht abholbar").wait_for()
        t = i.locator("[data-opkat-info-tag]").inner_text()
        s.goto(BASIS + "/uebersicht-produkt?p=510")
        i.get_by_text("An deinem Wunschtermin").wait_for()
        i.get_by_text("Zutaten und Allergene").click()
        u = i.inner_text()
        pruefe(f"W3 {name}", "Wunschtermin auf der Produktseite; ungeprüfte Angaben werden nie gezeigt", deutsch(tag(5)) in t and deutsch(tag(3)) in u and "noch keine geprüften" in u and "Zutaten: ungeprüft" not in u and "\nungeprüft" not in u and "keine kennzeichnung" not in u, (t, u))
        s.evaluate("fetch('/?wc-ajax=opw_uebersicht',{method:'POST',headers:{'X-OPW':'1'},body:new URLSearchParams({setzen:'1',tag:''})}).then(()=>window.fertig=1)")
        s.wait_for_function("window.fertig")
        setze(regeln={"produkte": produkte, "aktionen": [valentin]})
        s.goto(BASIS + "/uebersicht-aktion")
        s.locator("[data-opkat-frueh]:visible").nth(3).wait_for()
        fr = s.locator("[data-opkat-frueh]").all_inner_texts()
        pruefe(f"V12 {name}", "Aktion auf derselben Seite: eigener frühester Tag, nur ein Terminfeld", deutsch(tag(8)) in fr[0] and deutsch(tag(2)) in fr[1] and s.locator("[data-opkat-tag]").count() == 1, fr)
        feld.fill(tag(3))
        s.get_by_text("ist hier nichts abholbar").wait_for()
        s.get_by_text("2 Produkte am").wait_for()
        pruefe(f"V13 {name}", "Wunschtermin wirkt auf beide Bereiche", sicht.count() == 2)
        setze(regeln={"produkte": produkte}, optionen={"opw_modus": "aus"})
        s.goto(BASIS + "/uebersicht")
        s.wait_for_load_state("networkidle")
        pruefe(f"V14 {name}", "Warenkorb-Plugin aus: Übersicht wie bisher, kein Terminfeld", s.locator("[data-opkat-tag]").count() == 0 and sicht.count() == 4 and s.locator("[data-opkat-frueh]:visible").count() == 0)
        setze(regeln={"produkte": produkte}, optionen={"opw_modus": "verwalter"})
        s.goto(BASIS + "/uebersicht")
        s.wait_for_load_state("networkidle")
        pruefe(f"V15 {name}", "nur Vorschau: Kunden sehen kein Terminfeld", not s.locator("[data-opkat-tag]").is_visible() and sicht.count() == 4)
        leeren()
        setze(regeln={"produkte": produkte})
        korb = s.locator("dialog.opw[open]")
        for nr, form, text in (("F1", "#sorte", "Waldbeere"), ("F2", "#einfach", "Mix-Box 24")):
            s.goto(BASIS + "/formular")
            s.evaluate("window.gleich = 1")
            s.locator(f"{form} button").click()
            korb.get_by_text(text).first.wait_for()
            pruefe(f"{nr} {name}", "Kaufformular: Warenkorb öffnet sich ohne Neuladen und ohne Meldung", s.evaluate("window.gleich === 1") and s.locator(".woocommerce-message").count() == 0, s.url)
        zeilen = c.request.post(BASIS + "/?wc-ajax=opw_stand", headers={"X-OPW": "1"}).json()["zeilen"]
        pruefe(f"F3 {name}", "jedes Produkt genau einmal mit der gewählten Menge", [z["menge"] for z in zeilen if z["name"] == "Mix-Box 24"] == [2] and [z["menge"] for z in zeilen if z["variante"] == 5002] == [1], zeilen)
        s.goto(BASIS + "/formular")
        s.locator("#fehler button").click()
        s.locator(".woocommerce-error").wait_for()
        pruefe(f"F4 {name}", "nicht möglich: Grund steht auf der Seite, kein Warenkorb", korb.count() == 0)
        s.goto(BASIS + "/formular")
        s.evaluate("window.gleich = 1")
        s.get_by_text("Link", exact=True).click()
        korb.get_by_text("Mix-Box 24").wait_for()
        zeilen = c.request.post(BASIS + "/?wc-ajax=opw_stand", headers={"X-OPW": "1"}).json()["zeilen"]
        pruefe(f"F8 {name}", "Kauflink (Größe auf der Kachel): Warenkorb ohne Neuladen, genau einmal eingelegt", s.evaluate("window.gleich === 1") and s.locator(".woocommerce-message").count() == 0 and [z["menge"] for z in zeilen if z["name"] == "Mix-Box 24"] == [3], zeilen)
        s.goto(BASIS + "/formular")
        s.get_by_text("Fehlerlink", exact=True).click()
        s.locator(".woocommerce-error").wait_for()
        pruefe(f"F9 {name}", "Kauflink nicht möglich: Grund steht auf der Seite", korb.count() == 0)
        s.goto(BASIS + "/formular?add-to-cart=600&quantity=1")
        korb.get_by_text("Mix-Box 24").wait_for()
        pruefe(f"F5 {name}", "neu geladen und weitergeleitet: Warenkorb statt Meldung", s.locator(".woocommerce-message").count() == 0)
        s.goto(BASIS + "/formular")
        pruefe(f"F6 {name}", "normaler Seitenaufruf öffnet nichts", korb.count() == 0)
        gesendet = []
        s.route("**/formular", lambda w: (gesendet.append(1), w.abort()) if w.request.method == "POST" else w.continue_())
        s.locator("#sorte button").click()
        korb.wait_for()
        pruefe(f"F7 {name}", "Verbindungsabbruch: Warenkorb zeigt den Stand, nichts wird doppelt gesendet", len(gesendet) == 1, gesendet)
        s.unroute("**/formular")
        pruefe(f"V16 {name}", "keine Skriptfehler", not fehler, fehler)
        c.close()


def foto(a, s, name):
    if a.fotos:
        os.makedirs(a.fotos, exist_ok=True)
        s.screenshot(path=f"{a.fotos}/{name}.png")


def oberflaeche(a, setze, leeren, belegung):
    print("Oberfläche")
    leeren()
    os.environ["NO_PROXY"] = "127.0.0.1"
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium"))
        foto = lambda s, n: a.fotos and s.screenshot(path=os.path.join(a.fotos, n + ".png"))  # noqa: E731

        def waehlen(s, t):
            if not s.locator(f'[data-tag="{t}"]').count():
                s.get_by_label("Nächster Monat").click()
            s.locator(f'[data-tag="{t}"]').click()
        for name, breite, hoehe in (("rechner", 1280, 850), ("telefon", 390, 844)):
            c = br.new_context(viewport={"width": breite, "height": hoehe}, device_scale_factor=2)
            s = c.new_page()
            fehler = []
            s.on("pageerror", lambda e: fehler.append(str(e)))
            s.goto(BASIS)
            s.evaluate("async()=>{for(const u of ['/rein?p=500&v=5001&m=2','/rein?p=510&v=5102&m=1','/rein?p=600&m=1'])await fetch(u)}")
            s.get_by_role("link", name="Warenkorb").click()
            s.locator(".opw-zeile").nth(2).wait_for()
            r = s.locator(".opw").bounding_box()
            pruefe(f"O1 {name}", "öffnet seitlich, am Telefon ganze Breite", r["width"] == min(breite, 480) and r["x"] + r["width"] == breite and s.url == BASIS + "/", r)
            pruefe(f"O2 {name}", "Sonderzeichen im Namen sicher dargestellt", s.locator(".opw h3").nth(1).inner_text() == "Baklava & <Nuss>")
            pruefe(f"O3 {name}", "ohne Abholtag kein Weg zur Kasse", s.get_by_role("button", name="Bitte zuerst einen Abholtag wählen").is_disabled())
            s.get_by_role("button", name="Abholtag wählen", exact=True).click()
            s.locator(".opw-kalender").wait_for()
            gesperrt = s.locator(f'[data-tag="{tag(1)}"], [data-tag="{tag(6)}"]').evaluate_all("l=>l.every(b=>b.disabled&&b.getAttribute('aria-label').includes(': '))")
            pruefe(f"O4 {name}", "gesperrte Tage nicht wählbar, Grund auch für Vorleseprogramme", gesperrt)
            foto(s, f"warenkorb-kalender-{name}")
            waehlen(s, tag(3))
            s.get_by_role("link", name="Weiter zur Kasse").wait_for()
            pruefe(f"O5 {name}", "Abholtag oben sichtbar", deutsch(tag(3)) in s.locator("[data-opw-kurz]").inner_text())
            s.get_by_label("Mehr Waldbeere – Nougat").click()
            s.get_by_text("Noch 1 Stück bis 5 % Mengenrabatt.").wait_for()
            pruefe(f"O6 {name}", "Fokus bleibt nach dem Ändern auf der Taste", s.evaluate("document.activeElement.dataset.fokus") == "plus0", s.evaluate("document.activeElement.outerHTML"))
            s.get_by_label("Mehr Baklava").click()
            s.get_by_text("Mengenrabatt", exact=True).wait_for()
            foto(s, f"warenkorb-{name}")
            s.get_by_label("Größe von Waldbeere").select_option("5003")
            s.get_by_text("165,00 €").wait_for()
            for _ in range(3):
                n = s.locator(".opw-menge span").first.inner_text()
                s.get_by_label("Mehr Waldbeere – Nougat").click()
                s.wait_for_function("n=>document.querySelector('.opw-menge span').textContent!==n", arg=n)
            pruefe(f"O7 {name}", "zu viele: Grund an der Zeile, Kasse gesperrt", s.locator(".opw-problem .opw-grund").count() == 1 and s.get_by_role("button", name="Bitte die markierten Positionen prüfen").is_disabled())
            foto(s, f"warenkorb-hinweis-{name}")
            klein = s.locator(".opw button:visible, .opw select:visible").evaluate_all("l=>l.map(b=>b.getBoundingClientRect()).filter(r=>r.height<44).length")
            quer = s.evaluate("(()=>{const i=document.querySelector('.opw-inhalt');return i.scrollWidth-i.clientWidth})()")
            pruefe(f"O8 {name}", "Tasten mindestens 44 px hoch, nichts ragt seitlich heraus", klein == 0 and quer <= 0, (klein, quer))
            pruefe(f"O9 {name}", "Artikelliste behält genug Platz", s.locator(".opw-inhalt").bounding_box()["height"] > hoehe * .45, s.locator(".opw-inhalt").bounding_box())
            s.keyboard.press("Escape")
            pruefe(f"O10 {name}", "Escape schließt, Anzahl auf der Seite stimmt", not s.locator(".opw").is_visible() and s.locator("[data-opw-anzahl]").inner_text() == "9", s.locator("[data-opw-anzahl]").inner_text())
            s.goto(BASIS + "/kasse/")
            s.get_by_role("button", name="Abholtag ändern").click()
            s.get_by_label("Baklava & <Nuss> entfernen").click()
            s.locator(".opw-zeile").nth(2).wait_for(state="detached")
            with s.expect_navigation():
                s.get_by_label("Warenkorb schließen").click()
            pruefe(f"O11 {name}", "Kasse lädt nach einer Änderung neu", s.locator("#opw-termine li").count() == 2)
            pruefe(f"O12 {name}", "keine Skriptfehler", not fehler, fehler)
            c.close()
        uebersicht(a, setze, leeren, br)
        br.close()


if __name__ == "__main__":
    main()
