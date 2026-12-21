"""Serverstabilität: Arbeitsspeicher, Platte und schwere Hintergrundarbeiten.

1. **Eine schwere Arbeit zur Zeit.** Datensicherung, Wiederherstellungsprobe, Mail-Abruf und
   Suchindex dürfen nicht gleichzeitig laufen. ``schwer(name)`` regelt das – innerhalb des
   Programms und (über eine Sperrdatei) auch mit dem Update-Skript. Leichte Arbeiten warten
   nicht, sondern lassen ihren Durchgang aus und versuchen es beim nächsten Mal.
2. **Wächter.** Jede Minute werden freier Arbeitsspeicher, Auslagerungsspeicher (Swap),
   Plattenplatz, Last und der Speicherverbrauch des Programms gemessen. Die Werte stehen in
   ``DATA_DIR/systemzustand.log`` (eine Zeile je Minute, ohne Kundendaten, begrenzt auf
   etwa 2 MB) – so lässt sich nach einem Absturz nachlesen, was vorher los war. Bei
   ungewöhnlichen Werten gibt es eine Warnung (Protokoll und Push an die Verwaltung,
   höchstens alle 6 Stunden je Art).
3. **Gesundheit.** ``gesundheit()`` liefert den Zustand für ``/gesundheit`` (kurz, ohne
   Details) und für die Seite *System* (ausführlich, nur angemeldet).
"""
import contextlib
import fcntl
import json
import os
import shutil
import threading
import time
from datetime import datetime

DATEN = None
H = {}                       # melden(titel, text)
_innen = threading.Lock()
_aktuell = {"name": "", "seit": 0.0}
ZUSTAND = {"messung": {}, "warnungen": {}, "gestartet": time.time()}
_letzte_warnung = {}

# Grenzwerte (über Umgebungsvariablen anpassbar, ohne Programmänderung)
def _zahl(name, standard):
    try:
        return float(os.environ.get(name) or standard)
    except ValueError:
        return standard


def grenzen():
    return {
        "ram_frei_mb": _zahl("OP_WARN_RAM_FREI_MB", 250),          # weniger freier Arbeitsspeicher = Warnung
        "swap_belegt_prozent": _zahl("OP_WARN_SWAP_PROZENT", 80),
        "platte_frei_gb": _zahl("OP_WARN_PLATTE_FREI_GB", 3),
        "platte_frei_prozent": _zahl("OP_WARN_PLATTE_FREI_PROZENT", 10),
        "programm_mb": _zahl("OP_WARN_PROGRAMM_MB", 700),          # Speicher des Programms selbst
        "last_je_kern": _zahl("OP_WARN_LAST_JE_KERN", 2.0),
        "schwer_ram_frei_mb": _zahl("OP_SCHWER_RAM_FREI_MB", 300),  # schwere Arbeit nur mit so viel freiem Speicher
    }


def init(daten_ordner, helfer=None):
    global DATEN
    DATEN = daten_ordner
    H.update(helfer or {})


# ------------------------------------------------------------------ Messen

def speicher():
    """Werte aus /proc/meminfo in MB. Auf Systemen ohne /proc: leer."""
    werte = {}
    try:
        with open("/proc/meminfo") as f:
            for zeile in f:
                teile = zeile.split()
                if len(teile) >= 2:
                    werte[teile[0].rstrip(":")] = int(teile[1]) // 1024
    except OSError:
        return {}
    return {"gesamt_mb": werte.get("MemTotal", 0), "frei_mb": werte.get("MemAvailable", werte.get("MemFree", 0)),
            "swap_gesamt_mb": werte.get("SwapTotal", 0), "swap_frei_mb": werte.get("SwapFree", 0)}


def programm_mb(pid="self"):
    try:
        with open(f"/proc/{pid}/status") as f:
            for zeile in f:
                if zeile.startswith("VmRSS:"):
                    return int(zeile.split()[1]) // 1024
    except OSError:
        pass
    return 0


def platte(pfad=None):
    try:
        u = shutil.disk_usage(pfad or DATEN or "/")
        return {"gesamt_gb": round(u.total / 1e9, 1), "frei_gb": round(u.free / 1e9, 1), "frei_prozent": round(100 * u.free / u.total, 1) if u.total else 0}
    except OSError:
        return {}


def last():
    try:
        eins, fuenf, _ = os.getloadavg()
        return {"last_1": round(eins, 2), "last_5": round(fuenf, 2), "kerne": os.cpu_count() or 1}
    except OSError:
        return {}


def messen():
    m = {"zeit": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    m.update(speicher())
    m.update(platte())
    m.update(last())
    m["programm_mb"] = programm_mb()
    m["faeden"] = threading.active_count()
    m["schwere_arbeit"] = _aktuell["name"]
    return m


def genug_speicher(mindest_mb=None):
    s = speicher()
    if not s:
        return True
    return s["frei_mb"] >= (mindest_mb if mindest_mb is not None else grenzen()["schwer_ram_frei_mb"])


# ------------------------------------------------------------------ Eine schwere Arbeit zur Zeit

@contextlib.contextmanager
def schwer(name, warten=True, max_warten=None, speicher_pruefen=True):
    """``with schwer("sicherung") as frei:`` – ``frei`` ist False, wenn die Arbeit ausgelassen werden soll.

    ``warten=False``: nicht warten, wenn schon etwas läuft (für regelmäßige Arbeiten, die später erneut laufen).
    ``speicher_pruefen``: bei sehr wenig freiem Arbeitsspeicher wird nicht begonnen (warten=False) bzw. gewartet."""
    erlangt_innen = _innen.acquire(blocking=warten, timeout=max_warten if (warten and max_warten) else -1)
    if not erlangt_innen:
        yield False
        return
    fd = None
    try:
        if DATEN:
            try:
                fd = os.open(os.path.join(DATEN, ".sperre_schwer"), os.O_RDWR | os.O_CREAT, 0o600)
                fcntl.flock(fd, fcntl.LOCK_EX | (0 if warten else fcntl.LOCK_NB))
            except OSError:
                if fd is not None:
                    os.close(fd)
                    fd = None
                if not warten:
                    yield False
                    return
        if speicher_pruefen and not genug_speicher():
            if not warten:
                print(f"Ressourcen: '{name}' ausgelassen – zu wenig freier Arbeitsspeicher ({speicher().get('frei_mb')} MB).", flush=True)
                yield False
                return
            for _ in range(30):            # höchstens 5 Minuten auf Speicher warten, dann trotzdem (z. B. Sicherung muss laufen)
                time.sleep(10)
                if genug_speicher():
                    break
        _aktuell.update({"name": name, "seit": time.time()})
        try:
            yield True
        finally:
            _aktuell.update({"name": "", "seit": 0.0})
    finally:
        if fd is not None:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
        _innen.release()


def laeuft_gerade():
    return _aktuell["name"]


# ------------------------------------------------------------------ Wächter

def _protokoll(m):
    if not DATEN:
        return
    pfad = os.path.join(DATEN, "systemzustand.log")
    try:
        if os.path.exists(pfad) and os.path.getsize(pfad) > 2 * 1024 * 1024:
            os.replace(pfad, pfad + ".1")          # eine ältere Datei bleibt, mehr nicht
        fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    except OSError:
        pass


def pruefen(m):
    """-> Liste (art, text) der aktuellen Auffälligkeiten."""
    g, w = grenzen(), []
    if m.get("gesamt_mb") and m.get("frei_mb", 0) < g["ram_frei_mb"]:
        w.append(("ram", f"Nur noch {m['frei_mb']} MB Arbeitsspeicher frei (von {m['gesamt_mb']} MB)."))
    if m.get("swap_gesamt_mb"):
        belegt = 100 * (m["swap_gesamt_mb"] - m["swap_frei_mb"]) / m["swap_gesamt_mb"]
        if belegt > g["swap_belegt_prozent"]:
            w.append(("swap", f"Auslagerungsspeicher zu {belegt:.0f} % belegt."))
    elif m.get("gesamt_mb"):
        m["kein_swap"] = True
    if m.get("frei_gb") is not None and (m.get("frei_gb", 99) < g["platte_frei_gb"] or m.get("frei_prozent", 100) < g["platte_frei_prozent"]):
        w.append(("platte", f"Nur noch {m['frei_gb']} GB Plattenplatz frei ({m.get('frei_prozent')} %)."))
    if m.get("programm_mb", 0) > g["programm_mb"]:
        w.append(("programm", f"Das Programm belegt {m['programm_mb']} MB Arbeitsspeicher (ungewöhnlich hoch)."))
    if m.get("last_5") and m.get("kerne") and m["last_5"] > g["last_je_kern"] * m["kerne"]:
        w.append(("last", f"Hohe Auslastung: {m['last_5']} bei {m['kerne']} Prozessorkern(en)."))
    return w


def einmal():
    m = messen()
    warnungen = pruefen(m)
    m["warnungen"] = [a for a, _ in warnungen]
    ZUSTAND["messung"] = m
    ZUSTAND["warnungen"] = {a: t for a, t in warnungen}
    _protokoll(m)
    jetzt = time.time()
    for art, text in warnungen:
        if jetzt - _letzte_warnung.get(art, 0) < 6 * 3600:
            continue
        _letzte_warnung[art] = jetzt
        print("SERVERWARNUNG:", text, flush=True)
        if H.get("melden"):
            try:
                H["melden"]("Serverwarnung", text)
            except Exception:
                pass
    return m


def waechter_starten(sekunden=60):
    def lauf():
        while True:
            try:
                einmal()
            except Exception as f:
                print("Ressourcen-Wächter:", type(f).__name__, flush=True)
            time.sleep(sekunden)
    threading.Thread(target=lauf, name="systemwaechter", daemon=True).start()


def gesundheit(db_pruefen=None, faeden=None):
    """Ausführlicher Zustand (nur für angemeldete Verwaltung)."""
    m = ZUSTAND["messung"] or messen()
    namen = {t.name for t in threading.enumerate()}
    erwartet = faeden or []
    fehlen = [n for n in erwartet if n not in namen]
    db_ok = True
    if db_pruefen:
        try:
            db_ok = bool(db_pruefen())
        except Exception:
            db_ok = False
    return {"ok": db_ok and not fehlen, "datenbank": db_ok, "hintergrund_fehlt": fehlen, "messung": m,
            "warnungen": ZUSTAND["warnungen"], "laeuft_seit_min": round((time.time() - ZUSTAND["gestartet"]) / 60),
            "schwere_arbeit": _aktuell["name"]}
