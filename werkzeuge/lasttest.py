#!/usr/bin/env python3
"""Mehrbenutzertests mit realistischen Datenmengen.

Startet eine eigene Instanz mit eigenem Datenverzeichnis, füllt sie mit
künstlichen Daten in betriebsnaher Größe und prüft dann die Lagen, die im
Alltag zu Problemen führen:

1. gleichzeitige Warenbestellungen beider Standorte
2. gleichzeitige Zeiterfassungen
3. gleichzeitige Änderungen an denselben Bestellungen
4. ein lang laufender Vorgang, während andere weiterarbeiten
5. Datensicherung während laufender Schreibvorgänge
6. Datenbankkonflikte unter Last
7. doppelte Bestellungen

Aufruf aus dem Projektverzeichnis:

    python3 werkzeuge/lasttest.py                 # neuer Stand
    python3 werkzeuge/lasttest.py --alt <pfad>    # zum Vergleich ein anderer Stand

Es werden **keine** Produktivdaten angefasst: alles läuft in einem eigenen
Ordner unter /tmp und auf einem eigenen Port.
"""

import json
import os
import re
import shutil
import signal
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FADEN_FEHLER = []


class Faden(threading.Thread):
    """Wie ein normaler Faden, merkt sich aber Ausnahmen. Früher gingen sie
    verloren: ein abgebrochener Aufruf zählte dann nicht als Fehler."""

    def run(self):
        try:
            super().run()
        except BaseException as fehler:   # noqa: BLE001 - bewusst alles erfassen
            FADEN_FEHLER.append(f"{type(fehler).__name__}: {fehler}")


PORT = int(os.environ.get("LASTTEST_PORT", "8777"))
DATEN = os.environ.get("LASTTEST_DATEN", "/tmp/op-lasttest")
BASIS = f"http://127.0.0.1:{PORT}"
NOTZUGANG = "Kornfeld-Tulpe-5Q!Marzipan"   # nur künstlicher Testwert

# Betriebsnahe Größen
PRODUKTE = 300
BESTELLUNGEN = 2000
ZEITEN = 5000
BELEG_MB = 40

ergebnisse = []


def melde(nr, was, bestanden, bemerkung=""):
    ergebnisse.append((nr, was, bestanden, bemerkung))
    zeichen = "OK  " if bestanden else "FEHL"
    print(f"{nr:<6} {zeichen} {was}" + (f"   {bemerkung}" if bemerkung else ""))


class OhneUmleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OEFFNER = urllib.request.build_opener(OhneUmleitung)


def ruf(pfad, daten=None, cookie=None, timeout=180):
    koerper = urllib.parse.urlencode(daten).encode() if isinstance(daten, dict) else daten
    anfrage = urllib.request.Request(BASIS + pfad, data=koerper)
    if cookie:
        anfrage.add_header("Cookie", cookie)
    try:
        with OEFFNER.open(anfrage, timeout=timeout) as antwort:
            return antwort.status, antwort.read().decode("utf-8", "replace"), antwort.headers
    except urllib.error.HTTPError as fehler:
        return fehler.code, fehler.read().decode("utf-8", "replace"), fehler.headers


def merkmal(text):
    treffer = re.search(r'name="op_merkmal" value="([^"]+)"', text)
    return treffer.group(1) if treffer else ""


def cookie_von(kopf, name):
    for zeile in kopf.get_all("Set-Cookie") or []:
        if zeile.startswith(name + "="):
            return zeile.split(";")[0]
    return ""


# ---------------------------------------------------------------- Vorbereiten

def daten_erzeugen(verzeichnis):
    """Künstliche Daten in betriebsnaher Größe, direkt in die Datenbank."""
    db = os.path.join(verzeichnis, "bestellsystem.db")
    con = sqlite3.connect(db)
    jetzt = datetime.now()
    try:
        spalten = {r[1] for r in con.execute("PRAGMA table_info(products)")}
        for i in range(PRODUKTE):
            con.execute(
                "INSERT INTO products (name, package_size, category, source, "
                "visible_to, active, created_at) VALUES (?,?,?,?,?,1,?)",
                (f"Testartikel {i:03d}", f"{(i % 12) + 1} KG",
                 ["Eis", "Becher", "Kaffee & Co", "Tiefkühl"][i % 4],
                 ["Backring", "Transgourmet", "Amazon"][i % 3], "",
                 jetzt.isoformat(timespec="seconds")),
            )
        for i in range(BESTELLUNGEN):
            tag = (jetzt - timedelta(days=i % 180)).isoformat(timespec="seconds")
            con.execute(
                "INSERT INTO orders (order_number, location, ordered_by, note,"
                " pdf_filename, created_at) VALUES (?,?,?,?,?,?)",
                (f"B-{i:05d}", ["schwarzenbek", "buechen"][i % 2],
                 f"Testperson {i % 7}", "", f"bestellung-B-{i:05d}.pdf", tag),
            )
        bestell_ids = [r[0] for r in con.execute("SELECT id FROM orders").fetchall()]
        produkt_ids = [r[0] for r in con.execute("SELECT id FROM products").fetchall()]
        for i, bid in enumerate(bestell_ids):
            for j in range(3):
                con.execute(
                    "INSERT INTO order_items (order_id, product_id, product_name,"
                    " package_size, category, source, quantity) VALUES (?,?,?,?,?,?,?)",
                    (bid, produkt_ids[(i + j) % len(produkt_ids)],
                     f"Testartikel {(i + j) % PRODUKTE:03d}", "1 KG",
                     "Eis", "Backring", (j % 5) + 1),
                )
        zeit_spalten = {r[1] for r in con.execute("PRAGMA table_info(time_entries)")}
        for i in range(ZEITEN):
            tag = (jetzt - timedelta(days=i % 200)).strftime("%Y-%m-%d")
            ort = ["schwarzenbek", "buechen"][i % 2]
            con.execute(
                "INSERT INTO time_entries (location_id, location_name, employee_name,"
                " work_location, work_date, start_time, end_time, duration_minutes,"
                " created_at, edited) VALUES (?,?,?,?,?,?,?,?,?,0)",
                (ort, ort.capitalize(), f"Testperson {i % 9}", ort, tag,
                 "08:00", "16:30", 510, jetzt.isoformat(timespec="seconds")),
            )
        con.commit()
    finally:
        con.close()

    # Belege und Bilder, damit ein Sicherungslauf echte Arbeit hat
    archiv = os.path.join(verzeichnis, "buchhaltung", "archiv")
    os.makedirs(archiv, exist_ok=True)
    block = os.urandom(1024 * 1024)
    for i in range(BELEG_MB):
        with open(os.path.join(archiv, f"beleg_{i:03d}.pdf"), "wb") as f:
            f.write(block)

    # Zwei Standorte mit Passwort
    pfad = os.path.join(verzeichnis, "settings.json")
    with open(pfad, encoding="utf-8") as f:
        einstellungen = json.load(f)
    sys.path.insert(0, HIER)
    import sicherheit as sich
    einstellungen["locations"] = [
        {"id": "schwarzenbek", "name": "Schwarzenbek", "role": "standard",
         "password": sich.hashen("StandortPasswortEins"), "time_tracking_enabled": True,
         "full_assortment": True},
        {"id": "buechen", "name": "Büchen", "role": "standard",
         "password": sich.hashen("StandortPasswortZwei"), "time_tracking_enabled": True,
         "full_assortment": True},
    ]
    einstellungen["time_employees"] = [
        {"id": f"mlast{i}", "name": f"Testperson {i}", "active": True, "hourly_wage": 0, "unternehmen_id": 1} for i in range(9)
    ]
    # AP11: Zeiterfassung läuft nur noch am Standortgerät mit persönlicher PIN
    einstellungen["mitarbeiter_pins"] = {f"mlast{i}": {"hash": _pin_hash(pin_von(i)), "gesetzt": "2026-12-01"} for i in range(9)}
    einstellungen["mitarbeiter_pin_pruefwert"] = _pin_hash("__pruefung__")
    with open(pfad, "w", encoding="utf-8") as f:
        json.dump(einstellungen, f, indent=2, ensure_ascii=False)


def pin_von(i):
    return f"{3000 + i * 137:04d}"


def _pin_hash(pin):
    import hashlib
    import hmac
    schluessel = hashlib.sha256(("opa-peters-mitarbeiter-pin|lasttest-geheimnis").encode()).digest()
    return hmac.new(schluessel, str(pin).encode("utf-8"), hashlib.sha256).hexdigest()


def geraet_buchen(cookie, nummer, art, marke):
    """Standortgerät: PIN eingeben, dann buchen. -> (HTTP-Status, Text der Antwort)."""
    _, text, _ = ruf("/standort/zeit", cookie=cookie)
    status, antwort, _ = ruf("/standort/zeit/aktion", {"aktion": "anmelden", "pin": pin_von(nummer % 9), "op_merkmal": merkmal(text)}, cookie)
    sitz = re.search(r'name="sitzung" value="([^"]+)"', antwort)
    if status != 200 or not sitz:
        return status, antwort
    return ruf("/standort/zeit/aktion", {"aktion": "buchen", "art": art, "sitzung": sitz.group(1), "token": marke, "op_merkmal": merkmal(text)}, cookie)[:2]


def groesse(verzeichnis):
    summe = 0
    for wurzel, _, dateien in os.walk(verzeichnis):
        for d in dateien:
            try:
                summe += os.path.getsize(os.path.join(wurzel, d))
            except OSError:
                pass
    return summe / (1024 * 1024)


def starten(code_verzeichnis, verzeichnis, zusatz_umgebung=None):
    umgebung = dict(os.environ)
    umgebung.update({
        "DATA_DIR": verzeichnis, "HOST": "127.0.0.1", "PORT": str(PORT),
        "NOTZUGANG_PIN": NOTZUGANG, "ADMIN_PIN": NOTZUGANG,
        "SICHERUNG_KENNWORT": "Sorbet-Waffel-7Q!Kugelzeit", "PUBLIC_BASE_URL": BASIS,
        "APP_SECRET": "lasttest-geheimnis", "TEST_MODUS": "1",
    })
    umgebung.update(zusatz_umgebung or {})
    logdatei = os.environ.get("LASTTEST_SERVERLOG")      # zur Fehlersuche: Serverausgabe in eine Datei statt in die Röhre
    prozess = subprocess.Popen(
        [sys.executable, "-u", os.path.join(code_verzeichnis, "app.py")],
        cwd=code_verzeichnis, env=umgebung,
        stdout=open(logdatei, "a") if logdatei else subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    for _ in range(90):
        time.sleep(1)
        try:
            urllib.request.urlopen(BASIS + "/login", timeout=3).read()
            return prozess
        except Exception:
            if prozess.poll() is not None:
                print(prozess.stdout.read()[:3000])
                raise RuntimeError("Die Instanz ist nicht gestartet.")
    raise RuntimeError("Die Instanz antwortet nicht.")


def anmelden(standort, passwort):
    _, text, _ = ruf("/login")
    tok = merkmal(text)
    _, _, kopf = ruf("/login", {"buyer_key": standort, "pin": passwort, "op_merkmal": tok})
    return cookie_von(kopf, "buyer")


# ---------------------------------------------------------------- Die Proben

def probe_gleichzeitige_bestellungen(cookies):
    """Beide Standorte bestellen gleichzeitig, mehrfach."""
    anzahl_je_standort = 12
    fehler, angelegt = [], []
    sperre = threading.Lock()

    def bestellen(standort, cookie, nummer):
        _, text, _ = ruf("/", cookie=cookie)
        tok = merkmal(text)
        daten = {"ordered_by": f"Last {standort} {nummer}", "note": "", "op_merkmal": tok}
        ids = re.findall(r'data-product-id="(\d+)"', text)[:3]
        for pid in ids:
            daten[f"qty_{pid}"] = "2"
        status, inhalt, kopf = ruf("/order", daten, cookie)
        with sperre:
            if status in (200, 303):
                angelegt.append((standort, nummer))
            else:
                fehler.append(f"{standort}/{nummer}: HTTP {status}")

    faeden = []
    for nummer in range(anzahl_je_standort):
        for standort, cookie in cookies.items():
            faeden.append(Faden(target=bestellen, args=(standort, cookie, nummer)))
    start = time.time()
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    dauer = time.time() - start
    melde("L1", f"{len(faeden)} gleichzeitige Bestellungen beider Standorte",
          not fehler, f"{len(angelegt)} angenommen in {dauer:.1f}s"
          + ("; Fehler: " + "; ".join(fehler[:3]) if fehler else ""))
    return len(angelegt)


def probe_gleichzeitige_zeiten(cookies):
    fehler = []
    sperre = threading.Lock()

    def erfassen(standort, cookie, nummer):
        status, inhalt = geraet_buchen(cookie, nummer, "beginn", f"last-{standort}-{nummer}")
        with sperre:
            if status != 200 or "Traceback" in inhalt or "Internal Server Error" in inhalt:
                fehler.append(f"{standort}/{nummer}: HTTP {status}")

    faeden = [Faden(target=erfassen, args=(s, c, i))
              for i in range(20) for s, c in cookies.items()]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    con_ = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"), timeout=30)
    doppelt = con_.execute("SELECT COUNT(*) FROM (SELECT mitarbeiter_id FROM time_entries WHERE ende_utc IS NULL AND quelle='standort' GROUP BY mitarbeiter_id HAVING COUNT(*)>1)").fetchone()[0]
    offen = con_.execute("SELECT COUNT(DISTINCT mitarbeiter_id) FROM time_entries WHERE ende_utc IS NULL AND quelle='standort'").fetchone()[0]
    con_.close()
    melde("L2", f"{len(faeden)} gleichzeitige Zeiterfassungen am Standortgerät (je Person genau eine laufende Schicht)", not fehler and doppelt == 0 and offen == 9,
          "; ".join(fehler[:3]) if fehler else f"alle beantwortet, {offen} Personen eingestempelt, {doppelt} doppelt")


def probe_gleichzeitige_aenderungen(admin, bestell_ids):
    """Mehrere Fäden ändern denselben Bestellstatus."""
    fehler = []
    sperre = threading.Lock()
    ziel = bestell_ids[:6]

    def aendern(bid, nummer):
        _, text, _ = ruf("/admin/orders", cookie=admin)
        tok = merkmal(text)
        status, _, _ = ruf("/admin/orders/status", {
            "order_id": str(bid), "status": "erledigt" if nummer % 2 else "offen",
            "op_merkmal": tok,
        }, admin)
        with sperre:
            if status not in (200, 303):
                fehler.append(f"{bid}: HTTP {status}")

    faeden = [Faden(target=aendern, args=(bid, i))
              for bid in ziel for i in range(5)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    melde("L3", f"{len(faeden)} gleichzeitige Änderungen an {len(ziel)} Bestellungen",
          not fehler, "; ".join(fehler[:3]) if fehler else "keine verlorenen Änderungen")


def probe_langer_vorgang(admin, cookies):
    """Können andere weiterarbeiten, während ein langer Vorgang läuft?"""
    standort_cookie = list(cookies.values())[0]

    def messen(anzahl=10):
        werte = []
        for _ in range(anzahl):
            a = time.time()
            ruf("/", cookie=standort_cookie)
            werte.append((time.time() - a) * 1000)
        return werte

    ohne = messen()
    ergebnis = {}

    def langer():
        a = time.time()
        status, inhalt, _ = ruf("/admin/backup", cookie=admin, timeout=600)
        ergebnis["dauer"] = time.time() - a
        ergebnis["status"] = status
        ergebnis["bytes"] = len(inhalt)

    faden = Faden(target=langer)
    faden.start()
    time.sleep(0.4)
    mit = messen(15)
    faden.join()

    dauer = ergebnis.get("dauer", 0)
    md_ohne, md_mit = statistics.median(ohne), statistics.median(mit)
    melde("L4a", "Langer Vorgang braucht messbar Zeit", dauer > 1.0,
          f"Sicherungs-Download: {dauer:.1f}s, {ergebnis.get('bytes',0)/1e6:.1f} MB")
    melde("L4b", "Standort kann während des langen Vorgangs weiterarbeiten",
          md_mit < max(md_ohne * 6, md_ohne + 300),
          f"Bestellseite ohne {md_ohne:.0f} ms, während {md_mit:.0f} ms, "
          f"langsamste {max(mit):.0f} ms")
    return dauer, md_ohne, md_mit, max(mit)


def probe_sicherung_unter_last(admin, cookies):
    """Sicherung läuft, während geschrieben wird."""
    standort, cookie = list(cookies.items())[0]
    laeuft = threading.Event()
    laeuft.set()
    gezaehlt = {"ok": 0, "fehler": 0}
    sperre = threading.Lock()

    def schreiben():
        while laeuft.is_set():
            with sperre:
                gezaehlt["n"] = gezaehlt.get("n", 0) + 1
                marke = f"sicherung-{gezaehlt['n']}"
            status, inhalt = geraet_buchen(cookie, 1, "pause_beginn" if gezaehlt["n"] % 2 else "pause_ende", marke)
            with sperre:
                if status == 200 and "Traceback" not in inhalt:
                    gezaehlt["ok"] += 1
                else:
                    gezaehlt["fehler"] += 1

    faeden = [Faden(target=schreiben) for _ in range(4)]
    for f in faeden:
        f.start()
    _, text, _ = ruf("/admin/sicherung", cookie=admin)
    tok = merkmal(text)
    status, _, kopf = ruf("/admin/sicherung/erzeugen", {"op_merkmal": tok}, admin, timeout=600)
    laeuft.clear()
    for f in faeden:
        f.join()
    ort = kopf.get("Location") or ""
    melde("L5a", "Sicherung läuft trotz gleichzeitiger Schreibvorgänge",
          "msg=" in ort, f"{gezaehlt['ok']} Schreibvorgänge parallel, "
          f"{gezaehlt['fehler']} Fehler")
    # Prüfen
    _, text, _ = ruf("/admin/sicherung", cookie=admin)
    kennung = re.search(r'name="id" value="([^"]+)"', text)
    if kennung:
        tok = merkmal(text)
        _, _, kopf = ruf("/admin/sicherung/pruefen",
                         {"id": kennung.group(1), "op_merkmal": tok}, admin, timeout=600)
        ziel = kopf.get("Location") or ""
        _, inhalt, _ = ruf(ziel, cookie=admin) if ziel.startswith("/") else (0, "", None)
        melde("L5b", "Diese Sicherung ist in sich stimmig", "Bestanden" in inhalt,
              "Prüfung der Wiederherstellung bestanden" if "Bestanden" in inhalt
              else "Prüfung nicht bestanden")
    melde("L5c", "Keine Schreibfehler während der Sicherung",
          gezaehlt["fehler"] == 0, f"{gezaehlt['fehler']} Fehler")


def probe_datenbankkonflikte(verzeichnis):
    """Viele Schreiber auf derselben Datenbank – gibt es Sperrfehler?"""
    sys.path.insert(0, HIER)
    import datenbank as dbk
    pfad = os.path.join(verzeichnis, "bestellsystem.db")
    fehler = []
    geschrieben = {"n": 0}
    sperre = threading.Lock()

    def schreiber(nummer):
        con = dbk.verbinden(pfad)
        try:
            for i in range(40):
                try:
                    with dbk.transaktion(con):
                        con.execute(
                            "INSERT INTO time_entries (location_id, location_name,"
                            " employee_name, work_location, work_date, start_time,"
                            " end_time, duration_minutes, created_at, edited)"
                            " VALUES (?,?,?,?,?,?,?,?,?,0)",
                            ("schwarzenbek", "Schwarzenbek", f"Konflikt {nummer}",
                             "schwarzenbek", "2026-12-08", "08:00", "09:00", 60,
                             datetime.now().isoformat(timespec="seconds")),
                        )
                    with sperre:
                        geschrieben["n"] += 1
                except Exception as f:
                    with sperre:
                        fehler.append(f"{type(f).__name__}: {f}")
        finally:
            con.close()

    faeden = [Faden(target=schreiber, args=(i,)) for i in range(10)]
    start = time.time()
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    dauer = time.time() - start
    melde("L6", "400 Schreibvorgänge aus 10 Fäden ohne Sperrfehler", not fehler,
          f"{geschrieben['n']} geschrieben in {dauer:.1f}s"
          + ("; " + fehler[0] if fehler else ""))


def probe_doppelte_bestellung(cookies):
    """Zweimal dieselbe Bestellung sofort hintereinander."""
    standort, cookie = list(cookies.items())[0]
    _, text, _ = ruf("/", cookie=cookie)
    tok = merkmal(text)
    ids = re.findall(r'data-product-id="(\d+)"', text)[:2]
    vorgang = re.search(r'name="vorgang_id" value="([0-9a-f]{32})"', text)
    # Die Artikel wurden in L1 heute schon bestellt: die Wiederholung wird bewusst bestätigt (AP05).
    daten = {"ordered_by": "Doppeltest", "note": "doppelt", "op_merkmal": tok, "wiederholung_bestaetigt": "1",
             "vorgang_id": vorgang.group(1) if vorgang else ""}
    for pid in ids:
        daten[f"qty_{pid}"] = "3"
    ergebnis = []
    sperre = threading.Lock()

    def senden():
        status, _, _ = ruf("/order", dict(daten), cookie)
        with sperre:
            ergebnis.append(status)

    faeden = [Faden(target=senden) for _ in range(2)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    import sqlite3 as s3
    con = s3.connect(os.path.join(DATEN, "bestellsystem.db"))
    anzahl = con.execute(
        "SELECT COUNT(*) FROM orders WHERE ordered_by='Doppeltest'").fetchone()[0]
    con.close()
    melde("L7", "Doppelte Bestellung: zwei gleichzeitige Absendungen ergeben genau eine Bestellung (AP05)", anzahl == 1,
          f"{anzahl} Bestellung(en) aus 2 gleichzeitigen Absendungen")


# ---------------------------------------------------------------- Ablauf

def nur_daten(verzeichnis):
    """Nur künstliche Testdaten in ein Verzeichnis schreiben, ohne Lasttest.

    Für die Testumgebung: ``testumgebung.sh kuenstlich``. Es wird nichts
    aus dem Betrieb gelesen oder übernommen.
    """
    os.makedirs(verzeichnis, exist_ok=True)
    prozess = starten(HIER, verzeichnis)      # legt die Struktur an
    prozess.send_signal(signal.SIGTERM)
    prozess.wait(timeout=30)
    daten_erzeugen(verzeichnis)
    print(f"Künstliche Testdaten angelegt in {verzeichnis} ({groesse(verzeichnis):.1f} MB).")
    return 0


def main():
    if "--nur-daten" in sys.argv:
        return nur_daten(sys.argv[sys.argv.index("--nur-daten") + 1])
    code = HIER
    if "--alt" in sys.argv:
        code = sys.argv[sys.argv.index("--alt") + 1]
    print(f"Programmstand: {code}")
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN, exist_ok=True)

    print("Instanz starten und Struktur anlegen ...")
    prozess = starten(code, DATEN)
    prozess.send_signal(signal.SIGTERM)
    prozess.wait(timeout=30)

    print(f"Künstliche Daten erzeugen: {PRODUKTE} Artikel, {BESTELLUNGEN} Bestellungen, "
          f"{ZEITEN} Zeiteinträge, {BELEG_MB} MB Belege ...")
    daten_erzeugen(DATEN)
    print(f"Datenbestand: {groesse(DATEN):.1f} MB")

    prozess = starten(code, DATEN)
    try:
        # Erst über den Notfallzugang ein echtes Konto anlegen, dann damit
        # arbeiten. Der Notfallzugang selbst darf nur Konten und Sicherung –
        # mit ihm ließen sich die Bestellseiten gar nicht testen.
        _, text, _ = ruf("/admin/login")
        tok = merkmal(text)
        _, _, kopf = ruf("/admin/login", {"pin": NOTZUGANG, "op_merkmal": tok})
        notzugang_cookie = cookie_von(kopf, "admin")
        if not notzugang_cookie:
            print("Notfallzugang nicht möglich – Abbruch.")
            return 1
        _, text, _ = ruf("/admin/benutzer", cookie=notzugang_cookie)
        tok = merkmal(text)
        ruf("/admin/benutzer/neu", {
            "name": "Lasttest", "email": "lasttest@example.invalid",
            "passwort": "LasttestPasswort123", "rolle": "geschaeftsfuehrung",
            "unternehmen_id": "1", "op_merkmal": tok,
        }, notzugang_cookie)
        ruf("/admin/logout", cookie=notzugang_cookie)
        _, text, _ = ruf("/admin/login")
        tok = merkmal(text)
        _, _, kopf = ruf("/admin/login", {
            "email": "lasttest@example.invalid", "passwort": "LasttestPasswort123",
            "op_merkmal": tok,
        })
        admin = cookie_von(kopf, "admin")
        if not admin:
            print("Keine Anmeldung mit dem Testkonto möglich – Abbruch.")
            return 1
        cookies = {
            "schwarzenbek": anmelden("schwarzenbek", "StandortPasswortEins"),
            "buechen": anmelden("buechen", "StandortPasswortZwei"),
        }
        if not all(cookies.values()):
            print("Standort-Anmeldung fehlgeschlagen – Abbruch.")
            return 1
        con = sqlite3.connect(os.path.join(DATEN, "bestellsystem.db"))
        bestell_ids = [r[0] for r in con.execute(
            "SELECT id FROM orders ORDER BY id DESC LIMIT 10")]
        con.close()

        print("")
        probe_gleichzeitige_bestellungen(cookies)
        probe_gleichzeitige_zeiten(cookies)
        probe_gleichzeitige_aenderungen(admin, bestell_ids)
        probe_langer_vorgang(admin, cookies)
        probe_sicherung_unter_last(admin, cookies)
        probe_datenbankkonflikte(DATEN)
        probe_doppelte_bestellung(cookies)
    finally:
        prozess.send_signal(signal.SIGTERM)
        try:
            prozess.wait(timeout=30)
        except subprocess.TimeoutExpired:
            prozess.kill()

    melde("L0", "Kein Aufruf in einem Prüffaden ist abgebrochen",
          not FADEN_FEHLER,
          f"{len(FADEN_FEHLER)} abgebrochen, z. B. {FADEN_FEHLER[0]}" if FADEN_FEHLER else "alle durchgelaufen")
    bestanden = sum(1 for _, _, ok, _ in ergebnisse if ok)
    print(f"\n==== {bestanden} von {len(ergebnisse)} Proben bestanden ====")
    for nr, was, ok, bem in ergebnisse:
        if not ok:
            print(f"  OFFEN: {nr} {was} – {bem}")
    return 0 if bestanden == len(ergebnisse) else 1


if __name__ == "__main__":
    sys.exit(main())
