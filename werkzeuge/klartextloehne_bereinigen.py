#!/usr/bin/env python3
"""AP11-Nachbesserung – kontrollierte Prüfung und Bereinigung älterer Einstellungs-Kopien mit Klartextlöhnen.

Hintergrund: ``update.sh`` legt vor jedem Einspielen eine Kopie ``settings_<Zeit>.json`` an. Kopien aus der Zeit VOR der AP11-Übernahme enthalten
Stundenlöhne im Klartext. Dieses Werkzeug löscht NIE etwas.

Ablauf
  1. Vorschau (Standard, verändert nichts):  Liste der betroffenen Dateien mit Alter, Größe und Anzahl der Lohnangaben – nie die Beträge.
  2. --ausfuehren: Für jede Kopie (außer den geschützten, siehe unten)
       a) wird das Original verschlüsselt archiviert (Kennwort, scrypt/Fernet wie bei den Datensicherungen),
       b) das Archiv wird sofort wieder entschlüsselt und mit dem Original verglichen,
       c) erst danach werden die Lohnwerte der Kopie auf 0 gesetzt (Datei bleibt gültiges JSON, Rechte 600),
       d) ein Protokolleintrag (ohne Beträge) wird angehängt.
  3. --wiederherstellen <Archiv> <Zielpfad>: legt ein archiviertes Original wieder her (Rückweg der Bereinigung).

Geschützt (wird nie angefasst, nur gemeldet):
  - die aktuelle ``settings.json`` (gehört dem Programm; die Übernahme nach AP11 entfernt die Löhne dort selbst),
  - die jeweils NEUESTE Kopie ``settings_*.json`` (letzte Rückrollkopie von update.sh) – außer mit --auch-neueste,
  - alles, was jünger ist als --mindestalter-tage (Standard 0).
Voraussetzung für --ausfuehren: Der verschlüsselte Vergütungsverlauf existiert in der Datenbank (sonst wären die Löhne nirgends mehr gesichert)
und ``personal.key`` ist vorhanden.

Aufruf:
  python3 werkzeuge/klartextloehne_bereinigen.py <Datenordner> [<Sicherungsordner>]                       (Vorschau)
  python3 werkzeuge/klartextloehne_bereinigen.py <Datenordner> [<Sicherungsordner>] --ausfuehren --kennwort-datei <Datei>
Sicherungsordner: Standard ``<Datenordner>/../sicherungen`` wie von update.sh ($SICHER) – bitte angeben, falls abweichend.
Das Kennwort kommt aus einer Datei (Rechte 600) oder wird abgefragt; es steht nie in der Befehlszeile und nie in einem Protokoll.
"""
import getpass
import hashlib
import json
import os
import re
import sqlite3
import sys
import time

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)

MUSTER = re.compile(r'("(?:hourly_wage|stundenlohn|hourly_rate|monatsgehalt)"\s*:\s*)"?([0-9]+(?:[.,][0-9]+)?)"?', re.I)
ARCHIV_UNTER = os.path.join("sicherungen", "klartext_archiv")
LOGDATEI = "klartext_bereinigung.log"


def _anzahl(text):
    return sum(1 for m in MUSTER.finditer(text) if float(m.group(2).replace(",", ".")) > 0)


def _schwarzen(text):
    return MUSTER.sub(lambda m: m.group(1) + "0", text)


def _kandidaten(sicher_ordner, daten):
    """Alle Dateien, die Klartextlöhne enthalten könnten: settings_*.json, *.vor_zurueck, settings*.bak."""
    erg = []
    for ordner in {sicher_ordner, daten}:
        if not os.path.isdir(ordner):
            continue
        for n in os.listdir(ordner):
            if n == "settings.json":
                continue
            if (n.startswith("settings") and (n.endswith(".json") or n.endswith(".vor_zurueck") or n.endswith(".bak"))):
                erg.append(os.path.join(ordner, n))
    return sorted(set(erg))


def _verlauf_vorhanden(daten):
    db = os.path.join(daten, "bestellsystem.db")
    if not os.path.isfile(db):
        return False
    con = sqlite3.connect(db)
    try:
        return bool(con.execute("SELECT 1 FROM pers_verguetung LIMIT 1").fetchone())
    except sqlite3.DatabaseError:
        return False
    finally:
        con.close()


def _atomar_schreiben(pfad, daten_bytes):
    tmp = pfad + ".tmp-bereinigung"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)      # nie kurz weltlesbar
    with os.fdopen(fd, "wb") as f:
        f.write(daten_bytes)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, pfad)
    os.chmod(pfad, 0o600)


def vorschau(daten, sicher, mindestalter_tage=0, auch_neueste=False):
    """-> Liste von dicts: pfad, alter_tage, groesse, anzahl, aktion ('bereinigen' | 'geschuetzt: …' | 'nichts zu tun')."""
    dateien = _kandidaten(sicher, daten)
    kopien = [p for p in dateien if os.path.basename(p).startswith("settings_") and p.endswith(".json")]
    neueste = max(kopien, key=os.path.getmtime) if kopien else None
    jetzt = time.time()
    erg = []
    for p in dateien:
        try:
            text = open(p, "rb").read().decode("utf-8", "ignore")
        except OSError:
            continue
        n = _anzahl(text)
        alter = (jetzt - os.path.getmtime(p)) / 86400
        if not n:
            aktion = "nichts zu tun (keine Klartextlöhne)"
        elif p == neueste and not auch_neueste:
            aktion = "GESCHÜTZT: neueste Rückrollkopie von update.sh (bleibt unverändert, Rechte werden nur geprüft)"
        elif alter < mindestalter_tage:
            aktion = f"GESCHÜTZT: jünger als {mindestalter_tage} Tage"
        else:
            aktion = "bereinigen"
        erg.append({"pfad": p, "alter_tage": round(alter, 1), "groesse": os.path.getsize(p), "anzahl": n, "aktion": aktion, "modus": oct(os.stat(p).st_mode & 0o777)})
    return erg


def ausfuehren(daten, sicher, kennwort, mindestalter_tage=0, auch_neueste=False):
    import geheimnisse
    import sicherung as sic
    grund = geheimnisse.schwaches_geheimnis(kennwort, geheimnisse.MIN_DOWNLOAD)
    if grund:
        raise ValueError(f"Das Kennwort ist zu schwach: {grund}.")
    if not _verlauf_vorhanden(daten):
        raise ValueError("Abbruch: In der Datenbank gibt es noch keinen (verschlüsselten) Vergütungsverlauf. Zuerst die Übernahme der Personaldaten ausführen und prüfen – "
                         "sonst wären die Löhne nach der Bereinigung nirgends mehr gesichert.")
    if not (os.environ.get("PERSONAL_SCHLUESSEL_DATEI") or os.path.join(daten, "personal.key")) or not os.path.isfile(os.environ.get("PERSONAL_SCHLUESSEL_DATEI") or os.path.join(daten, "personal.key")):
        raise ValueError("Abbruch: personal.key fehlt. Ohne diesen Schlüssel sind die übernommenen Löhne nicht lesbar.")
    archiv = os.path.join(daten, ARCHIV_UNTER)
    os.makedirs(archiv, mode=0o700, exist_ok=True)
    os.chmod(archiv, 0o700)
    ergebnis = []
    for z in vorschau(daten, sicher, mindestalter_tage, auch_neueste):
        if z["aktion"] != "bereinigen":
            if z["anzahl"]:
                os.chmod(z["pfad"], 0o600)           # geschützte Datei: zumindest Rechte sicherstellen
            ergebnis.append((z["pfad"], z["aktion"]))
            continue
        roh = open(z["pfad"], "rb").read()
        sha = hashlib.sha256(roh).hexdigest()
        ziel = os.path.join(archiv, f"{os.path.basename(z['pfad'])}.{sha[:12]}.verschluesselt")
        if not os.path.exists(ziel):
            _atomar_schreiben(ziel, sic.verschluesseln(roh, kennwort))
        # Gegenprobe: das Archiv muss sich entschlüsseln lassen und dem Original entsprechen
        if hashlib.sha256(sic.entschluesseln(open(ziel, "rb").read(), kennwort)).hexdigest() != sha:
            raise ValueError(f"Abbruch: Gegenprobe des Archivs für {os.path.basename(z['pfad'])} fehlgeschlagen. Es wurde nichts verändert.")
        neu = _schwarzen(roh.decode("utf-8"))
        json.loads(neu)                                  # muss gültiges JSON bleiben
        zeit_alt = os.stat(z["pfad"])
        _atomar_schreiben(z["pfad"], neu.encode("utf-8"))
        os.utime(z["pfad"], (zeit_alt.st_atime, zeit_alt.st_mtime))       # Alter bleibt erhalten (Aufbewahrungsregeln, Reihenfolge der Rückrollkopien)
        with open(os.path.join(daten, LOGDATEI), "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} bereinigt {os.path.basename(z['pfad'])} ({z['anzahl']} Lohnangaben, ohne Beträge) "
                    f"vorher {sha[:12]} nachher {hashlib.sha256(neu.encode()).hexdigest()[:12]} archiv {os.path.basename(ziel)}\n")
        os.chmod(os.path.join(daten, LOGDATEI), 0o600)
        ergebnis.append((z["pfad"], f"bereinigt, Original verschlüsselt archiviert ({os.path.basename(ziel)})"))
    return ergebnis


def wiederherstellen(archiv_pfad, ziel, kennwort):
    import sicherung as sic
    roh = sic.entschluesseln(open(archiv_pfad, "rb").read(), kennwort)
    if os.path.exists(ziel + ".wiederhergestellt"):
        raise ValueError("Die Zieldatei existiert schon.")
    _atomar_schreiben(ziel + ".wiederhergestellt", roh)
    return ziel + ".wiederhergestellt"


def _kennwort(args):
    if "--kennwort-datei" in args:
        pfad = args[args.index("--kennwort-datei") + 1]
        if os.stat(pfad).st_mode & 0o077:
            raise ValueError("Die Kennwort-Datei darf nur für den Eigentümer lesbar sein (chmod 600).")
        return open(pfad, encoding="utf-8").read().strip()
    return getpass.getpass("Kennwort für das verschlüsselte Archiv: ")


def main(args):
    pos = [a for a in args if not a.startswith("--")]
    # Werte von Optionen aus den Positionsargumenten entfernen
    for opt in ("--kennwort-datei", "--mindestalter-tage"):
        if opt in args:
            wert = args[args.index(opt) + 1]
            if wert in pos:
                pos.remove(wert)
    if not pos:
        print(__doc__)
        return 2
    if "--wiederherstellen" in args:
        arch, ziel = pos[0], pos[1]
        print("Wiederhergestellt als:", wiederherstellen(arch, ziel, _kennwort(args)))
        return 0
    daten = pos[0]
    sicher = pos[1] if len(pos) > 1 else os.path.join(os.path.dirname(os.path.abspath(daten)), "sicherungen")
    mind = int(args[args.index("--mindestalter-tage") + 1]) if "--mindestalter-tage" in args else 0
    auch = "--auch-neueste" in args
    liste = vorschau(daten, sicher, mind, auch)
    if "--ausfuehren" not in args:
        print("VORSCHAU – es wird nichts verändert.\n")
        if not liste:
            print("Keine Einstellungs-Kopien gefunden.")
        for z in liste:
            print(f"  {z['pfad']}\n    Alter {z['alter_tage']} Tage, {z['groesse']} Bytes, Rechte {z['modus']}, {z['anzahl']} Lohnangabe(n) → {z['aktion']}")
        print("\nZum Ausführen: --ausfuehren --kennwort-datei <Datei>. Es wird nie gelöscht; Originale werden verschlüsselt archiviert.")
        return 1 if any(z["anzahl"] for z in liste) else 0
    try:
        for pfad, was in ausfuehren(daten, sicher, _kennwort(args), mind, auch):
            print(f"  {pfad}: {was}")
    except ValueError as f:
        print(str(f))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
