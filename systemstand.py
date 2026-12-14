#!/usr/bin/env python3
"""AP13: Versionsanzeige und Aktualisierungswunsch der Entwicklungsinstanz.

Die Webanwendung führt NIE selbst einen Befehl aus. Sie liest nur den Stand (Programmstand aus dem Quelltext, Git-Stand aus den Git-Dateien,
Update-Ergebnis aus ``<Daten>/update/stand.json``) und darf – nur in der Entwicklungsinstanz – eine Anforderungsdatei mit GENAU EINER
geprüften Commit-Kennung (40 Hexziffern) oder dem Wort „zurück“ schreiben. Ein fest installiertes, nur dem Betreiber gehörendes Skript
(``werkzeuge/test_update_wrapper.sh``, auf dem Server nach /usr/local/sbin kopiert) liest diese Datei, prüft sie noch einmal und führt das
Update durch: Sicherung, neuer Stand, Programmprüfung, Funktionstest, bei Fehlern Rückkehr zum alten Stand.
"""
import json
import os
import re
import time

PROGRAMM_VERSION = "13.0 (Arbeitspaket 13, Entwicklungsstand)"
ARBEITSPAKET = "AP13"
KENNUNG = re.compile(r"^[0-9a-f]{40}$")
_MAX_STAND_BYTES = 20000


def _lies(pfad, grenze=_MAX_STAND_BYTES):
    try:
        with open(pfad, "r", encoding="utf-8", errors="replace") as f:
            return f.read(grenze)
    except OSError:
        return ""


def git_stand(basis):
    """(Commit, Zweig) – aus den Git-Dateien gelesen, ohne einen Befehl auszuführen. Unbekannt -> ('', '')."""
    git = os.path.join(basis, ".git")
    if os.path.isfile(git):                                    # Arbeitsbaum mit Verweisdatei
        z = _lies(git).strip()
        if z.startswith("gitdir:"):
            git = os.path.normpath(os.path.join(basis, z[7:].strip()))
    kopf = _lies(os.path.join(git, "HEAD")).strip()
    if not kopf:
        return "", ""
    if kopf.startswith("ref:"):
        ref = kopf[4:].strip()
        zweig = ref.rsplit("/", 1)[-1] if ref.startswith("refs/heads/") else ref
        sha = _lies(os.path.join(git, ref)).strip()
        if not KENNUNG.match(sha):
            for z in _lies(os.path.join(git, "packed-refs"), 4_000_000).splitlines():
                if z.endswith(" " + ref) and KENNUNG.match(z.split(" ", 1)[0]):
                    sha = z.split(" ", 1)[0]
        return (sha if KENNUNG.match(sha) else ""), zweig
    return (kopf if KENNUNG.match(kopf) else ""), "(fester Stand)"


def stand_datei(daten_dir):
    return os.path.join(daten_dir, "update", "stand.json")


def letztes_update(daten_dir):
    """Ergebnis des letzten Update-Laufs oder {} – nur Felder mit bekanntem Typ werden übernommen."""
    try:
        d = json.loads(_lies(stand_datei(daten_dir)) or "{}")
    except ValueError:
        return {}
    if not isinstance(d, dict):
        return {}
    erg = {}
    for k in ("commit", "commit_vorher", "zeit", "status", "meldung", "aktion"):
        v = d.get(k)
        if isinstance(v, str):
            erg[k] = v[:300]
    return erg


def anforderung_offen(daten_dir):
    return os.path.exists(os.path.join(daten_dir, "update", "anforderung"))


def info(basis, daten_dir, test_modus):
    sha, zweig = git_stand(basis)
    u = letztes_update(daten_dir) if test_modus else {}
    return {
        "version": PROGRAMM_VERSION, "arbeitspaket": ARBEITSPAKET, "commit": sha, "zweig": zweig,
        "modus": "Entwicklungsinstanz (Testbetrieb, nicht produktiv)" if test_modus else "Produktivbetrieb",
        "test_modus": bool(test_modus), "update": u, "offen": anforderung_offen(daten_dir) if test_modus else False,
    }


def anfordern(daten_dir, test_modus, aktion, kennung, wer):
    """Schreibt die Anforderung. -> (ok, Meldung). Nur Entwicklungsinstanz; nur eine Anforderung gleichzeitig."""
    if not test_modus:
        return False, "Aktualisierungen der produktiven Anwendung laufen nur über das Server-Skript update.sh – nicht über diese Seite."
    if aktion == "zurueck":
        inhalt = "aktion=zurueck\n"
    elif aktion == "aktualisieren":
        k = (kennung or "").strip().lower()
        if not KENNUNG.match(k):
            return False, "Bitte die vollständige Commit-Kennung (40 Zeichen aus 0–9 und a–f) eintragen."
        inhalt = f"aktion=aktualisieren\nsha={k}\n"
    else:
        return False, "Unbekannte Aktion."
    ordner = os.path.join(daten_dir, "update")
    os.makedirs(ordner, exist_ok=True)
    ziel = os.path.join(ordner, "anforderung")
    if os.path.lexists(ziel):
        return False, "Es wartet bereits eine Anforderung. Bitte warten, bis sie bearbeitet ist."
    sicher = re.sub(r"[^A-Za-z0-9@._-]", "", wer or "")[:80]
    tmp = ziel + ".neu"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(inhalt + f"von={sicher}\nzeit={time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    os.replace(tmp, ziel)
    return True, "Die Aktualisierung wurde angefordert. Sie startet automatisch; diese Seite zeigt danach das Ergebnis."
