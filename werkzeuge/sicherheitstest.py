#!/usr/bin/env python3
"""Prüft die Sicherheitszusagen aus AP02 – wiederholbar.

Startet eigene Instanzen mit eigenem Datenverzeichnis und prüft, dass die
Zusagen auch dann halten, wenn jemand sie absichtlich umgehen will: direkte
Adressaufrufe, abgeschickte Formulare ohne Merkmal, der Notfallzugang auf
fremden Seiten, die Sperre für ein zweites Unternehmen.

    python3 werkzeuge/sicherheitstest.py

Es werden keine Produktivdaten angefasst.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = int(os.environ.get("SICHERHEITSTEST_PORT", "8778"))
DATEN = "/tmp/op-sicherheitstest"
BASIS = f"http://127.0.0.1:{PORT}"

ergebnisse = []


def melde(nr, was, bestanden, bemerkung=""):
    ergebnisse.append((nr, was, bestanden, bemerkung))
    print(f"{nr:<6} {'OK  ' if bestanden else 'FEHL'} {was}"
          + (f"   {bemerkung}" if bemerkung else ""))


class OhneUmleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OEFFNER = urllib.request.build_opener(OhneUmleitung)


def ruf(pfad, daten=None, cookie=None, kopfzeilen=None, timeout=60):
    koerper = urllib.parse.urlencode(daten).encode() if isinstance(daten, dict) else daten
    anfrage = urllib.request.Request(BASIS + pfad, data=koerper)
    if cookie:
        anfrage.add_header("Cookie", cookie)
    for name, wert in (kopfzeilen or {}).items():
        anfrage.add_header(name, wert)
    try:
        with OEFFNER.open(anfrage, timeout=timeout) as antwort:
            return antwort.status, antwort.read().decode("utf-8", "replace"), antwort.headers
    except urllib.error.HTTPError as f:
        return f.code, f.read().decode("utf-8", "replace"), f.headers


def merkmal(text):
    t = re.search(r'name="op_merkmal" value="([^"]+)"', text)
    return t.group(1) if t else ""


def cookie_von(kopf, name):
    for zeile in kopf.get_all("Set-Cookie") or []:
        if zeile.startswith(name + "="):
            return zeile.split(";")[0]
    return ""


def starten(umgebung_extra=None, warten=60):
    umgebung = dict(os.environ)
    umgebung.update({"DATA_DIR": DATEN, "HOST": "127.0.0.1", "PORT": str(PORT),
                     "APP_SECRET": "sicherheitstest", "TEST_MODUS": "1"})
    for schluessel in ("NOTZUGANG_PIN", "ADMIN_PIN",
                       "ZWEITES_UNTERNEHMEN_FREIGEGEBEN"):
        umgebung.pop(schluessel, None)
    umgebung.update(umgebung_extra or {})
    prozess = subprocess.Popen([sys.executable, "-u", os.path.join(HIER, "app.py")],
                               cwd=HIER, env=umgebung,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for _ in range(warten):
        time.sleep(1)
        try:
            urllib.request.urlopen(BASIS + "/login", timeout=3).read()
            return prozess
        except Exception:
            if prozess.poll() is not None:
                print(prozess.stdout.read()[:2000])
                raise RuntimeError("Instanz nicht gestartet")
    raise RuntimeError("Instanz antwortet nicht")


def beenden(prozess):
    prozess.send_signal(signal.SIGTERM)
    try:
        prozess.wait(timeout=30)
    except subprocess.TimeoutExpired:
        prozess.kill()
    time.sleep(1)


def einrichtungsschluessel():
    pfad = os.path.join(DATEN, "ersteinrichtung.txt")
    return open(pfad).read().strip() if os.path.exists(pfad) else ""


# ------------------------------------------------------------------ Durchgang

def main():
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN, exist_ok=True)

    # ---- Durchgang 1: ohne gesetzte Umgebungsvariablen
    print("Durchgang 1: keine PIN, keine Freigabe gesetzt\n")
    p = starten()
    try:
        # S1 keine eingebaute PIN
        _, text, _ = ruf("/admin/login")
        tok = merkmal(text)
        status, inhalt, kopf = ruf("/admin/login", {"pin": "1234", "op_merkmal": tok})
        drin = bool(cookie_von(kopf, "admin"))
        melde("P1", "Die alte Vorgabe-PIN 1234 kommt nicht mehr herein",
              not drin, f"HTTP {status}")

        # S2 Ersteinrichtung braucht den Einmalschlüssel
        schluessel = einrichtungsschluessel()
        _, text, _ = ruf("/admin/ersteinrichtung")
        tok = merkmal(text)
        status, inhalt, kopf = ruf("/admin/ersteinrichtung", {
            "schluessel": "falsch", "name": "Boeser", "email": "b@example.invalid",
            "passwort": "EinLangesPasswort1", "passwort2": "EinLangesPasswort1",
            "op_merkmal": tok})
        melde("P2", "Ersteinrichtung mit falschem Schlüssel abgewiesen",
              not cookie_von(kopf, "admin"), f"HTTP {status}")

        melde("P3", "Der Einrichtungsschlüssel steht nur auf dem Server",
              bool(schluessel) and schluessel not in inhalt,
              "in Datei und Protokoll, nicht in der Webseite")

        # S3 richtiger Schlüssel richtet ein
        _, text, _ = ruf("/admin/ersteinrichtung")
        tok = merkmal(text)
        status, inhalt, kopf = ruf("/admin/ersteinrichtung", {
            "schluessel": schluessel, "name": "Betreiber",
            "email": "chef@example.invalid", "passwort": "EinLangesPasswort1",
            "passwort2": "EinLangesPasswort1", "op_merkmal": tok})
        admin = cookie_von(kopf, "admin")

        def konten_zaehlen():
            import sqlite3 as s3
            try:
                c = s3.connect(os.path.join(DATEN, "bestellsystem.db"))
                n = c.execute("SELECT COUNT(*) FROM sich_benutzer").fetchone()[0]
                c.close()
                return n
            except Exception:
                return None

        melde("P4", "Ersteinrichtung mit richtigem Schlüssel legt das Konto an",
              konten_zaehlen() == 1,
              f"HTTP {status}, Konten in der Datenbank: {konten_zaehlen()}")

        # S4 Schlüssel ist verbraucht
        _, text, _ = ruf("/admin/ersteinrichtung")
        tok = merkmal(text)
        status, inhalt, kopf2 = ruf("/admin/ersteinrichtung", {
            "schluessel": schluessel, "name": "Zweiter",
            "email": "zwei@example.invalid", "passwort": "EinLangesPasswort2",
            "passwort2": "EinLangesPasswort2", "op_merkmal": tok})
        melde("P5", "Der Einrichtungsschlüssel gilt nur einmal",
              konten_zaehlen() == 1 and not cookie_von(kopf2, "admin"),
              f"HTTP {status}, Konten weiterhin: {konten_zaehlen()}")
        melde("P5b", "Die Schlüsseldatei ist nach dem Gebrauch weg",
              not os.path.exists(os.path.join(DATEN, "ersteinrichtung.txt")),
              "verbraucht")

        if not admin:
            _, text, _ = ruf("/admin/login")
            tok = merkmal(text)
            _, _, kopf = ruf("/admin/login", {"email": "chef@example.invalid",
                                              "passwort": "EinLangesPasswort1",
                                              "op_merkmal": tok})
            admin = cookie_von(kopf, "admin")

        # S5 CSRF: Formular ohne Merkmal
        status, _, _ = ruf("/admin/benutzer/neu", {
            "name": "Ohne Merkmal", "email": "x@example.invalid",
            "passwort": "Passwort12345", "rolle": "geschaeftsfuehrung"}, admin)
        melde("P6", "Formular ohne Merkmal wird abgewiesen", status == 403, f"HTTP {status}")

        # S6 CSRF: fremde Herkunft, unter einem echten Namen. Mit gültigem
        # Merkmal – es muss trotzdem abgewiesen werden.
        _, text, _ = ruf("/admin/benutzer", cookie=admin)
        tok = merkmal(text)
        status, _, _ = ruf("/admin/benutzer/neu", {
            "name": "Fremde Herkunft", "email": "y@example.invalid",
            "passwort": "Passwort12345", "rolle": "geschaeftsfuehrung",
            "op_merkmal": tok}, admin,
            {"Origin": "https://boese-seite.example",
             "Host": "bestellung.opapeters.de"})
        melde("P7", "Fremde Herkunft wird auch mit gültigem Merkmal abgewiesen",
              status == 403, f"HTTP {status}")

        # Gegenprobe: liegt ein Webserver davor, der den echten Namen nicht
        # weitergibt, darf die Herkunft nicht entscheiden – sonst käme
        # niemand mehr herein. Dann zählt das Merkmal.
        _, text, _ = ruf("/admin/benutzer", cookie=admin)
        tok = merkmal(text)
        status, _, _ = ruf("/admin/benutzer/neu", {
            "name": "Hinter Webserver", "email": "z@example.invalid",
            "passwort": "Passwort12345", "rolle": "geschaeftsfuehrung",
            "op_merkmal": tok}, admin,
            {"Origin": "https://bestellung.opapeters.de"})
        melde("P7b", "Hinter einem Webserver bleibt die Anmeldung möglich",
              status in (200, 303),
              f"HTTP {status} – internes Gastgeber-Feld entscheidet nicht")

        # Und ohne Merkmal bleibt es auch dort verschlossen
        status, _, _ = ruf("/admin/benutzer/neu", {
            "name": "Weder noch", "email": "w@example.invalid",
            "passwort": "Passwort12345", "rolle": "geschaeftsfuehrung"}, admin,
            {"Origin": "https://boese-seite.example"})
        melde("P7c", "Ohne Merkmal bleibt es auch hinter einem Webserver dicht",
              status == 403, f"HTTP {status}")

        # S7 ohne Anmeldung keine Verwaltungsseite
        gesperrt = []
        for seite in ("/admin/benutzer", "/admin/sicherung", "/admin/unternehmen",
                      "/admin/protokoll", "/admin/geraete", "/admin/sitzungen",
                      "/admin/zwei-faktor"):
            status, _, kopf = ruf(seite)
            if not (status in (302, 303) or status == 403):
                gesperrt.append(f"{seite}: HTTP {status}")
        melde("P8", "Verwaltungsseiten sind ohne Anmeldung nicht erreichbar",
              not gesperrt, "; ".join(gesperrt[:3]) if gesperrt else "7 Seiten geprüft")

        # S8 Standortanmeldung kommt nicht in die Verwaltung
        einst = os.path.join(DATEN, "settings.json")
        with open(einst, encoding="utf-8") as f:
            daten = json.load(f)
        sys.path.insert(0, HIER)
        import sicherheit as sich
        daten["locations"] = [{"id": "test", "name": "Test",
                               "password": sich.hashen("StandortGeheim1"),
                               "role": "standard"}]
        with open(einst, "w", encoding="utf-8") as f:
            json.dump(daten, f, indent=2, ensure_ascii=False)
        beenden(p)
        p = starten()
        _, text, _ = ruf("/login")
        tok = merkmal(text)
        _, _, kopf = ruf("/login", {"buyer_key": "test", "pin": "StandortGeheim1",
                                    "op_merkmal": tok})
        standort = cookie_von(kopf, "buyer")
        verletzt = []
        if standort:
            for seite in ("/admin/benutzer", "/admin/sicherung", "/admin/unternehmen",
                          "/admin/protokoll"):
                status, _, _ = ruf(seite, cookie=standort)
                if status == 200:
                    verletzt.append(seite)
        melde("P9", "Die Standortanmeldung öffnet keine Verwaltungsseite",
              bool(standort) and not verletzt,
              "; ".join(verletzt) if verletzt else "4 Seiten geprüft")

        # S9 Standort ohne Passwort ist gesperrt
        with open(einst, encoding="utf-8") as f:
            daten = json.load(f)
        daten["locations"].append({"id": "offen", "name": "Ohne Passwort",
                                   "password": "", "role": "standard"})
        with open(einst, "w", encoding="utf-8") as f:
            json.dump(daten, f, indent=2, ensure_ascii=False)
        beenden(p)
        p = starten()
        _, text, _ = ruf("/login")
        tok = merkmal(text)
        _, _, kopf = ruf("/login", {"buyer_key": "offen", "pin": "",
                                    "op_merkmal": tok})
        melde("P10", "Ein Standort ohne gesetztes Passwort ist gesperrt",
              not cookie_von(kopf, "buyer"), "leere Eingabe genügt nicht")

        # S10 Fehlversuche werden gebremst
        gesperrt_ab = 0
        for i in range(12):
            _, text, _ = ruf("/login")
            tok = merkmal(text)
            _, antwort, _ = ruf("/login", {"buyer_key": "test", "pin": f"falsch{i}",
                                            "op_merkmal": tok})
            if "warten" in antwort.lower() or "zu viele" in antwort.lower():
                gesperrt_ab = i + 1
                break
        melde("P11", "Nach mehreren Fehlversuchen wird gesperrt",
              0 < gesperrt_ab <= 10,
              f"Sperre greift ab dem {gesperrt_ab}. Fehlversuch" if gesperrt_ab
              else "keine Sperre erkannt")

        # S11 richtiges Passwort geht danach noch
        time.sleep(2)
        _, text, _ = ruf("/login")
        tok = merkmal(text)
        _, _, kopf = ruf("/login", {"buyer_key": "test", "pin": "StandortGeheim1",
                                    "op_merkmal": tok})
        melde("P12", "Während der Sperre kommt auch das richtige Passwort nicht herein",
              not cookie_von(kopf, "buyer"),
              "die Sperre gilt für die Kennung, nicht für die Eingabe")
    finally:
        beenden(p)

    # ---- Durchgang 2: Notfallzugang gesetzt
    print("\nDurchgang 2: Notfallzugang gesetzt\n")
    p = starten({"NOTZUGANG_PIN": "LangerNotfallZugang"})
    try:
        _, text, _ = ruf("/admin/login")
        tok = merkmal(text)
        status, _, kopf = ruf("/admin/login", {"pin": "LangerNotfallZugang",
                                               "op_merkmal": tok})
        not_cookie = cookie_von(kopf, "admin")
        melde("P13", "Der Notfallzugang kommt mit langem Wert herein",
              bool(not_cookie), f"HTTP {status}")

        erlaubt, verboten = [], []
        for seite in ("/admin/benutzer", "/admin/sicherung", "/admin/geraete"):
            status, _, _ = ruf(seite, cookie=not_cookie)
            (erlaubt if status == 200 else verboten).append(f"{seite} ({status})")
        melde("P14", "Der Notfallzugang darf Konten, Sicherung und Geräte",
              len(erlaubt) == 3, "; ".join(verboten) if verboten else "3 Seiten offen")

        gesperrt, durchgelassen = [], []
        for seite in ("/admin/orders", "/admin/buchhaltung/", "/admin/settings",
                      "/admin/produkte", "/admin/unternehmen", "/admin/zeiten"):
            status, _, _ = ruf(seite, cookie=not_cookie)
            (gesperrt if status != 200 else durchgelassen).append(f"{seite} ({status})")
        melde("P15", "Der Notfallzugang kommt nicht an das Tagesgeschäft",
              not durchgelassen,
              "; ".join(durchgelassen) if durchgelassen
              else f"{len(gesperrt)} Seiten gesperrt")

        _, text, _ = ruf("/admin/protokoll", cookie=not_cookie)
        melde("P16", "Die Nutzung des Notfallzugangs steht im Protokoll",
              "notzugang" in text.lower() or "notfall" in text.lower(),
              "Eintrag gefunden" if "notzugang" in text.lower() else "nichts gefunden")

        # kurzer Notfallzugang wird abgewiesen
        beenden(p)
        p = starten({"NOTZUGANG_PIN": "1234"})
        _, text, _ = ruf("/admin/login")
        tok = merkmal(text)
        _, _, kopf = ruf("/admin/login", {"pin": "1234", "op_merkmal": tok})
        melde("P17", "Ein zu kurzer Notfallzugang wird nicht angenommen",
              not cookie_von(kopf, "admin"), "Mindestlänge acht Zeichen")
    finally:
        beenden(p)

    # ---- Durchgang 3: Sperre für ein zweites Unternehmen
    print("\nDurchgang 3: Sperre für ein zweites Unternehmen\n")
    sys.path.insert(0, HIER)
    import importlib
    import datenbank as dbk
    import mandanten as mand
    importlib.reload(mand)
    dbpfad = os.path.join(DATEN, "bestellsystem.db")
    mand.init(dbpfad, os.path.join(DATEN, "buchhaltung", "buchhaltung.db"))
    try:
        bereit, offen, freigabe = mand.bereit_fuer_zweites()
        melde("P18", "Ohne Freigabe meldet die Sperre: nicht bereit",
              not bereit and not freigabe, f"{offen} offene Abfragen, Freigabe {freigabe}")
        fehler = ""
        try:
            mand.anlegen("Fremdfirma", ["Irgendwo"])
        except Exception as f:
            fehler = str(f)
        melde("P19", "Das Anlegen eines zweiten Unternehmens wird verweigert",
              bool(fehler), fehler[:90])
        os.environ[mand.FREIGABE_VARIABLE] = "ja"
        bereit2, offen2, freigabe2 = mand.bereit_fuer_zweites()
        melde("P20", "Freigabe allein genügt nicht – die offenen Abfragen zählen auch",
              freigabe2 and not bereit2,
              f"Freigabe {freigabe2}, aber {offen2} Abfragen offen")
        fehler2 = ""
        try:
            mand.anlegen("Fremdfirma", ["Irgendwo"])
        except Exception as f:
            fehler2 = str(f)
        melde("P21", "Auch mit Freigabe bleibt es verweigert, solange Abfragen offen sind",
              bool(fehler2), fehler2[:90])
        os.environ.pop(mand.FREIGABE_VARIABLE, None)
    finally:
        pass

    bestanden = sum(1 for _, _, ok, _ in ergebnisse if ok)
    print(f"\n==== {bestanden} von {len(ergebnisse)} Prüfungen bestanden ====")
    for nr, was, ok, bem in ergebnisse:
        if not ok:
            print(f"  FEHLGESCHLAGEN: {nr} {was} – {bem}")
    return 0 if bestanden == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
