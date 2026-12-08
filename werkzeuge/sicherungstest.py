#!/usr/bin/env python3
"""Gezielte Tests der Datensicherung (Verschlüsselung, zweiter Ort, Rechte).

Arbeitet ausschließlich mit selbst erzeugten, künstlichen Daten in einem
temporären Verzeichnis. Aufruf aus dem Hauptverzeichnis:

    python3 werkzeuge/sicherungstest.py
"""
import os
import shutil
import sqlite3
import stat
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)

STARK = "Sorbet-Waffel-7Q!Kugelzeit"   # nur für diesen Test
MARKE = "KANARIE-sicherungstest-geheim"

ergebnisse = []


def melde(nr, text, ok, detail=""):
    ergebnisse.append(ok)
    print(f"{nr:5} {'OK  ' if ok else 'FEHLER'} {text}   {detail}")


def rechte(pfad):
    return stat.S_IMODE(os.stat(pfad).st_mode)


def alle_dateien(wurzel):
    for w, _, fs in os.walk(wurzel):
        for f in fs:
            yield os.path.join(w, f)


def main():
    arbeit = tempfile.mkdtemp(prefix="op-sicherungstest-")
    daten = os.path.join(arbeit, "daten")
    extern = os.path.join(arbeit, "extern")
    os.makedirs(os.path.join(daten, "buchhaltung"))
    os.makedirs(extern)
    for pfad in (os.path.join(daten, "bestellsystem.db"),
                 os.path.join(daten, "buchhaltung", "buchhaltung.db")):
        c = sqlite3.connect(pfad)
        c.execute("CREATE TABLE t (x TEXT)")
        c.execute("INSERT INTO t VALUES (?)", (MARKE,))
        c.commit()
        c.close()
    with open(os.path.join(daten, "settings.json"), "w") as f:
        f.write('{"geheim": "%s"}' % MARKE)
    os.environ["DATA_DIR"] = daten
    os.environ.pop("SICHERUNG_EXTERN", None)
    os.environ.pop("SICHERUNG_KENNWORT", None)
    import sicherung as s
    s.init(daten, {"bestellsystem": os.path.join(daten, "bestellsystem.db"),
                   "buchhaltung": os.path.join(daten, "buchhaltung", "buchhaltung.db")})

    def pakete():
        return sorted(os.listdir(s.PAKETE))

    try:
        # 1 ohne Kennwort
        s.KENNWORT_AUF_PLATTE = ""
        s.EXTERN = ""
        e = s.erzeugen("test")
        melde("S1", "Ohne Verschlüsselungskennwort wird nicht gesichert",
              not e["erfolg"] and "unverschlüsselt" in e["fehler"], e["fehler"][:60])
        melde("S1b", "Dabei entsteht keine Datei, auch keine unverschlüsselte",
              not [p for p in pakete() if p.startswith("opa-peters_")], str(pakete()))
        st = s.status()
        melde("S1c", "Der Zustand zeigt das fehlende Kennwort an",
              bool(st.get("verschluesselung_problem")), "")

        # 2 schwaches Kennwort
        for schwach in ("kurz", "aaaaaaaaaaaaaaaaaaaa", "BackupBackup12345!"):
            s.KENNWORT_AUF_PLATTE = schwach
            e = s.erzeugen("test")
            melde("S2", f"Schwaches Kennwort wird abgelehnt ({schwach[:6]}…)",
                  not e["erfolg"] and not [p for p in pakete() if p.startswith("opa-peters_")],
                  e["fehler"][:50])

        # 3 starkes Kennwort
        s.KENNWORT_AUF_PLATTE = STARK
        e = s.erzeugen("test")
        melde("S3", "Mit starkem Kennwort gelingt die Sicherung", e["erfolg"], e["fehler"])
        dateien = [p for p in pakete() if p.startswith("opa-peters_")]
        melde("S3b", "Nur eine verschlüsselte Datei, kein unverschlüsseltes Paket",
              len(dateien) == 1 and dateien[0].endswith(".verschluesselt"), str(dateien))
        pfad = os.path.join(s.PAKETE, dateien[0])
        roh = open(pfad, "rb").read()
        melde("S3c", "Der Inhalt ist nicht lesbar (Kennzeichen vorhanden, keine Klartextmarke)",
              roh.startswith(b"OPSIC1\n") and MARKE.encode() not in roh, "")
        melde("S3d", "Rechte: Datei nur für den Dienst, Ordner gesperrt",
              rechte(pfad) == 0o600 and rechte(s.PAKETE) == 0o700,
              f"Datei {oct(rechte(pfad))}, Ordner {oct(rechte(s.PAKETE))}")
        melde("S3e", "Im ganzen Sicherungsbereich steht die Marke nirgends im Klartext",
              not any(MARKE.encode() in open(p, "rb").read() for p in alle_dateien(s.BASIS)
                      if not p.endswith("/Historie.json") or True), "")

        # 4 zweiter Ort gelingt
        s.EXTERN = extern
        e = s.erzeugen("test")
        melde("S4", "Zweiter Ort: Kopie abgelegt und als ok gemeldet",
              e["erfolg"] and e["extern_status"] == "ok", e["extern_status"])
        ext = list(alle_dateien(extern))
        melde("S4b", "Am zweiten Ort liegt nur Verschlüsseltes, mit gleicher Prüfsumme",
              len(ext) == 1 and ext[0].endswith(".verschluesselt")
              and MARKE.encode() not in open(ext[0], "rb").read()
              and s._pruefsumme(ext[0]) == s._pruefsumme(os.path.join(s.PAKETE, e["datei"])),
              str([os.path.basename(x) for x in ext]))
        melde("S4c", "Keine halbfertige .teil-Datei am zweiten Ort",
              not [x for x in ext if x.endswith(".teil")], "")
        melde("S4d", "Rechte der Kopie am zweiten Ort", rechte(ext[0]) == 0o600, oct(rechte(ext[0])))

        # 5 zweiter Ort scheitert, lokal gelingt
        s.EXTERN = os.path.join(arbeit, "gibt-es-nicht")
        e = s.erzeugen("test")
        melde("S5", "Lokal erfolgreich, aber der zweite Ort wird ausdrücklich als FEHLGESCHLAGEN geführt",
              e["erfolg"] and e["extern_status"] == "fehlgeschlagen" and bool(e["extern_fehler"]),
              f"{e['extern_status']}: {e['extern_fehler'][:50]}")
        st = s.status()
        melde("S5b", "Der Zustand enthält eine Warnung zur externen Sicherung",
              bool(st.get("extern_warnung")) and st.get("extern_status") == "fehlgeschlagen",
              str(st.get("extern_warnung"))[:70])
        # Der zweite Ort ist eine Datei statt eines Ordners
        datei_statt_ordner = os.path.join(arbeit, "ich-bin-eine-datei")
        open(datei_statt_ordner, "w").write("x")
        s.EXTERN = datei_statt_ordner
        e2 = s.erzeugen("test")
        melde("S5c", "Auch ein unbrauchbarer zweiter Ort gilt als fehlgeschlagen",
              e2["erfolg"] and e2["extern_status"] == "fehlgeschlagen", e2["extern_status"])

        # 6 nicht eingerichtet
        s.EXTERN = ""
        e = s.erzeugen("test")
        melde("S6", "Ohne zweiten Ort: Status ‚nicht eingerichtet‘, nicht ‚ok‘",
              e["extern_status"] == "nicht_eingerichtet", e["extern_status"])

        # 7 Wiederherstellungsprüfung, Prüfstand danach leer
        s.KENNWORT_AUF_PLATTE = STARK
        bericht = s.pruefwiederherstellung(e["id"])
        rest = list(alle_dateien(s.PRUEFSTAND)) if os.path.isdir(s.PRUEFSTAND) else []
        # Die künstlichen Datenbanken enthalten nur eine Tabelle; die
        # Strukturprüfungen der Anwendung können daher nicht alle bestehen.
        # Entscheidend: Entschlüsseln und Auspacken haben funktioniert und es
        # gibt einen Bericht mit Prüfungen.
        melde("S7", "Prüfwiederherstellung entschlüsselt und prüft",
              bool(bericht.get("pruefungen")) and bericht.get("id") == e["id"],
              f"{len(bericht.get('pruefungen', []))} Prüfungen, Erfolg gesamt: {bericht.get('erfolg')}")
        melde("S7b", "Danach liegt nichts Entschlüsseltes im Prüfstand", not rest, str(rest[:2]))

        # 8 falsches Kennwort
        s.KENNWORT_AUF_PLATTE = "Ein-ganz-anderes-Kennwort-8z!"
        try:
            s.pruefwiederherstellung(e["id"])
            falsch = False
        except Exception:
            falsch = True
        melde("S8", "Mit falschem Kennwort lässt sich nichts entschlüsseln", falsch, "")
        s.KENNWORT_AUF_PLATTE = STARK

        # 9 Download nur mit starkem Kennwort
        try:
            s.download_bytes(e["id"], "kurz")
            ok = False
        except ValueError:
            ok = True
        melde("S9", "Der Download verlangt ein starkes Kennwort", ok, "")
        daten_dl, name = s.download_bytes(e["id"], "Tulpen-Gurke-4Zebra!Mond")
        melde("S9b", "Der Download ist verschlüsselt", MARKE.encode() not in daten_dl
              and name.endswith(".verschluesselt"), name[:40])
    finally:
        shutil.rmtree(arbeit, ignore_errors=True)
    n, ok = len(ergebnisse), sum(ergebnisse)
    print(f"\n==== {ok} von {n} Prüfungen bestanden ====")
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
