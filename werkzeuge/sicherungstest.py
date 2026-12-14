#!/usr/bin/env python3
"""Gezielte Tests der Datensicherung (Verschlüsselung, zweiter Ort, Rechte).

Arbeitet ausschließlich mit selbst erzeugten, künstlichen Daten in einem
temporären Verzeichnis. Aufruf aus dem Hauptverzeichnis:

    python3 werkzeuge/sicherungstest.py
"""
import os
import time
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


def fehlt_wirft(fkt, meldung=False):
    try:
        fkt()
    except Exception as f:
        return str(f) if meldung else True
    return False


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

        # 10 Eindeutige Kennungen: mehrere Sicherungen in derselben Sekunde (Ursache der früheren Zufallsfehler)
        s.EXTERN = ""
        s.KENNWORT_AUF_PLATTE = STARK
        vorher = len([x for x in s.liste() if x.get("erfolg")])
        folge = [s.erzeugen("test") for _ in range(6)]
        kennungen = [x["id"] for x in folge]
        melde("S10", "Sechs Sicherungen direkt hintereinander: alle erfolgreich, sechs verschiedene Kennungen",
              all(x["erfolg"] for x in folge) and len(set(kennungen)) == 6, f"{len(set(kennungen))} verschiedene")
        melde("S10b", "Jede Kennung hat ihre eigene Datei, keine wurde überschrieben",
              len({x["datei"] for x in folge}) == 6
              and all(os.path.exists(os.path.join(s.PAKETE, x["datei"])) for x in folge), "")
        import threading
        parallel, fehler_p = [], []
        def lauf():
            try:
                parallel.append(s.erzeugen("test"))
            except Exception as ex:
                fehler_p.append(repr(ex))
        faeden = [threading.Thread(target=lauf) for _ in range(6)]
        [f.start() for f in faeden]
        [f.join() for f in faeden]
        melde("S10c", "Sechs gleichzeitig gestartete Sicherungen: keine Fehler, sechs eigene Kennungen und Dateien",
              not fehler_p and len(parallel) == 6 and all(x["erfolg"] for x in parallel)
              and len({x["id"] for x in parallel}) == 6 and len({x["datei"] for x in parallel}) == 6, str(fehler_p)[:80])
        ids_hist = [x["id"] for x in s.liste()]
        melde("S10d", "In der Historie kommt keine Kennung doppelt vor", len(ids_hist) == len(set(ids_hist)), "")
        melde("S10e", "Jede dieser Sicherungen lässt sich prüfen und zurückspielen",
              all(s.pruefwiederherstellung(x["id"])["id"] == x["id"] for x in folge[:2] + parallel[:2]), "")

        # 11 Aufräumen: nur nach Frist, nie ein Paket in Benutzung, nichts Fremdes
        s.BEHALTEN_TAEGLICH, s.BEHALTEN_MONATLICH = 3, 0
        fremd = os.path.join(s.PAKETE, "fremd.txt")
        open(fremd, "w").write("x")
        entfernt = s.aufraeumen()
        vorhanden = [x for x in s.liste(nur_erfolgreiche=True) if not x.get("entfernt")
                     and os.path.exists(os.path.join(s.PAKETE, x["datei"]))]
        melde("S11", "Aufräumen behält genau die eingestellte Zahl neuester Pakete", len(vorhanden) == 3,
              f"{len(vorhanden)} behalten, {len(entfernt)} entfernt")
        melde("S11b", "Entfernte Pakete bleiben in der Historie als ‚entfernt‘ stehen",
              any(x.get("entfernt") for x in s.liste()), "")
        melde("S11c", "Eine frische unbekannte Datei im Paketordner wird nicht angefasst", os.path.exists(fremd), "")
        os.remove(fremd)
        aelteste = vorhanden[-1]
        with s._prozesssperre("paket", exklusiv=False):     # ein Paket wird gerade gelesen
            e_weg = s.aufraeumen()
        melde("S11d", "Wird gerade ein Paket gelesen, wird nichts gelöscht (Aufräumen wartet bis zum nächsten Mal)",
              e_weg == [] and os.path.exists(os.path.join(s.PAKETE, aelteste["datei"])), "")
        stoer = []
        def pruefer():
            try:
                for _ in range(3):
                    s.pruefwiederherstellung(vorhanden[0]["id"])
            except Exception as ex:
                stoer.append(repr(ex))
        def aufraeumer():
            for _ in range(10):
                s.aufraeumen()
        t1, t2 = threading.Thread(target=pruefer), threading.Thread(target=aufraeumer)
        t1.start(); t2.start(); t1.join(); t2.join()
        melde("S11e", "Aufräumen und Prüfwiederherstellung gleichzeitig: kein Fehler, das neueste Paket bleibt", not stoer, str(stoer)[:80])
        s.BEHALTEN_TAEGLICH, s.BEHALTEN_MONATLICH = 30, 12

        # 12 Abgebrochene Reste und ausgefallene externe Kopie
        alt = os.path.join(s.BASIS, ".arbeit_alt_abgebrochen")
        os.makedirs(alt)
        os.utime(alt, (time.time() - 10 * 3600, time.time() - 10 * 3600))
        s.aufraeumen()
        melde("S12", "Der Rest eines abgebrochenen Laufs (Arbeitsordner) wird aufgeräumt", not os.path.exists(alt), "")
        s.EXTERN = os.path.join(arbeit, "extern-spaeter")
        ef = s.erzeugen("test")
        os.makedirs(s.EXTERN)
        nachgeholt = s.extern_nachholen()
        e_neu = s.eintrag(ef["id"])
        melde("S12b", "Eine fehlgeschlagene externe Kopie wird nachgeholt und dann als ok geführt",
              ef["extern_status"] == "fehlgeschlagen" and nachgeholt >= 1 and e_neu["extern_status"] == "ok",
              f"{ef['extern_status']} -> {e_neu['extern_status']}")
        s.EXTERN = ""

        # 13 Vollständigkeit: Datenbanktabellen und Ordner der Pakete AP03–AP08 sind im Paket und kommen zurück
        con = sqlite3.connect(os.path.join(daten, "bestellsystem.db"))
        tabellen = ["stamm_lieferanten", "einkaufspreis_historie", "sich_benutzer", "unternehmen", "kb_bestellungen",
                    "kb_posten", "kb_dokumente", "shop_produkte", "shop_reservierungen", "prod_aufgaben", "prod_verlauf",
                    "mail_versand", "auf_aenderungen",
                    "ap09_kalk_auswirkungen", "ap09_kalk_vk_historie", "ap09_rg_rechnungen", "ap09_rg_positionen", "ap09_inventur_posten"]
        for t in tabellen:
            con.execute(f"CREATE TABLE IF NOT EXISTS {t} (x TEXT)")
            con.execute(f"INSERT INTO {t} VALUES (?)", (MARKE,))
        # AP09: der Schreibschutz festgeschriebener Inventuren (Auslöser in der Datenbank) muss mitgesichert werden
        con.execute("CREATE TRIGGER IF NOT EXISTS trg_ap09_probe BEFORE UPDATE ON ap09_inventur_posten BEGIN SELECT RAISE(ABORT,'festgeschrieben'); END")
        con.commit(); con.close()
        ordner_test = ["uploads/shop", "ablage/auftrag", "ablage/buchhaltung", "orders", "order_images", "importe", "time_exports"]
        for rel in ordner_test:
            os.makedirs(os.path.join(daten, rel), exist_ok=True)
            open(os.path.join(daten, rel, "probe.bin"), "wb").write(MARKE.encode() + rel.encode())
        ev = s.erzeugen("test")
        bv = s.pruefwiederherstellung(ev["id"])
        melde("S13", "Die Sicherung ist erfolgreich", ev["erfolg"], ev["fehler"])
        inhalt = (s.eintrag(ev["id"]).get("inhalt") or {}).get("je_ordner", {})
        melde("S13b", "Alle Datenordner (auch die Dokumentenablage aus AP07 und die Shop-Bilder) liegen im Paket",
              inhalt.get("ablage", 0) >= 1 and inhalt.get("uploads", 0) >= 1 and inhalt.get("orders", 0) >= 1
              and inhalt.get("order_images", 0) >= 1 and inhalt.get("importe", 0) >= 1, str(inhalt)[:100])
        # Paket entschlüsseln und Inhalt selbst nachsehen
        import io, tarfile
        roh = open(s.paket_pfad(ev["id"]), "rb").read()
        tar = tarfile.open(fileobj=io.BytesIO(s.entschluesseln(roh, STARK)), mode="r:gz")
        namen = tar.getnames()
        fehlend = [rel for rel in ordner_test if not any(n.endswith(rel + "/probe.bin") for n in namen)]
        melde("S13c", "Jede Probedatei steckt im entschlüsselten Paket", not fehlend, str(fehlend))
        db_im_paket = [n for n in namen if n.endswith("bestellsystem.db")]
        tmp = tempfile.mkdtemp(dir=arbeit)
        with tarfile.open(fileobj=io.BytesIO(s.entschluesseln(roh, STARK)), mode="r:gz") as t2_:
            t2_.extractall(tmp)
        con2 = sqlite3.connect(os.path.join(tmp, db_im_paket[0]))
        fehl_t = []
        for t in tabellen:
            try:
                n = con2.execute(f"SELECT COUNT(*) FROM {t} WHERE x=?", (MARKE,)).fetchone()[0]
            except Exception:
                n = 0
            if n != 1:
                fehl_t.append(t)
        trigger_da = con2.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name='trg_ap09_probe'").fetchone()[0]
        try:
            con2.execute("UPDATE ap09_inventur_posten SET x='y'")
            trigger_wirkt = False
        except sqlite3.DatabaseError:
            trigger_wirkt = True
        con2.close()
        melde("S13d", "Alle geprüften Tabellen aus AP03–AP09 sind mit ihren Zeilen im Paket", not fehl_t, str(fehl_t))
        melde("S13d2", "AP09: der Schreibschutz festgeschriebener Inventuren (Datenbank-Auslöser) steckt im Paket und wirkt", trigger_da == 1 and trigger_wirkt)
        vollst = [p_ for p_ in bv["pruefungen"] if p_[0].startswith("Dokumente, Bilder")]
        melde("S13e", "Die Prüfwiederherstellung vergleicht die Dateizahlen je Ordner (inklusive Ablage) und bestätigt sie",
              bool(vollst) and vollst[0][1] and "keine Vergleichszahlen" not in vollst[0][2], str(vollst)[:90])
        # 14 AP10: Buchhaltungsdatenbank (neue Tabellen, Dokumentverknüpfungen), Exportstände und Dokumentenablage kommen zurück
        bh_db = os.path.join(daten, "buchhaltung", "buchhaltung.db")
        c10 = sqlite3.connect(bh_db)
        for tb in ("bank_dateien", "abgleich_log", "abgleich_abgelehnt", "export_staende"):
            c10.execute(f"CREATE TABLE IF NOT EXISTS {tb} (x TEXT)")
            c10.execute(f"INSERT INTO {tb} VALUES (?)", (MARKE,))
        c10.execute("CREATE TABLE IF NOT EXISTS belege_doc (doc_id INTEGER, beleg INTEGER)")
        c10.execute("INSERT INTO belege_doc VALUES (4711, 1)")
        c10.commit(); c10.close()
        os.makedirs(os.path.join(daten, "buchhaltung", "export"), exist_ok=True)
        open(os.path.join(daten, "buchhaltung", "export", "Steuerberater_2026-11_erstellt_x.zip"), "wb").write(MARKE.encode() + b"-zip")
        open(os.path.join(daten, "zugang.key"), "wb").write(b"GEHEIMER-SCHLUESSEL-" + MARKE.encode())
        e10 = s.erzeugen("test")
        melde("S14", "AP10: Sicherung mit Buchhaltungsdaten gelingt", e10["erfolg"], e10["fehler"])
        roh10 = open(s.paket_pfad(e10["id"]), "rb").read()
        klar10 = s.entschluesseln(roh10, STARK)
        with tarfile.open(fileobj=io.BytesIO(klar10), mode="r:gz") as t10:
            namen10 = t10.getnames()
            tmp10 = tempfile.mkdtemp(dir=arbeit)
            t10.extractall(tmp10)
        melde("S14b", "AP10: die gespeicherten Steuerberater-Exportstände liegen im Paket",
              any(n_.endswith("buchhaltung/export/Steuerberater_2026-11_erstellt_x.zip") for n_ in namen10))
        bhp = [n_ for n_ in namen10 if n_.endswith("buchhaltung.db")]
        fehl10 = []
        if bhp:
            c11 = sqlite3.connect(os.path.join(tmp10, bhp[0]))
            for tb in ("bank_dateien", "abgleich_log", "abgleich_abgelehnt", "export_staende"):
                try:
                    if c11.execute(f"SELECT COUNT(*) FROM {tb} WHERE x=?", (MARKE,)).fetchone()[0] != 1:
                        fehl10.append(tb)
                except Exception:
                    fehl10.append(tb)
            try:
                if c11.execute("SELECT doc_id FROM belege_doc").fetchone()[0] != 4711:
                    fehl10.append("belege_doc")
            except Exception:
                fehl10.append("belege_doc")
            c11.close()
        else:
            fehl10 = ["keine Buchhaltungsdatenbank im Paket"]
        melde("S14c", "AP10: neue Buchhaltungstabellen und Dokumentverknüpfungen kommen mit ihren Zeilen zurück", not fehl10, str(fehl10))
        melde("S14d", "Schlüsseldatei zugang.key liegt NICHT im Paket (Zugangsschutz bleibt getrennt)",
              not any(n_.endswith("zugang.key") for n_ in namen10) and b"GEHEIMER-SCHLUESSEL" not in klar10)
        # 15 AP11: Personaldaten kommen mit, der Schlüssel personal.key bleibt draußen, Exportstände liegen im Paket
        c15 = sqlite3.connect(os.path.join(daten, "bestellsystem.db"))
        for tb in ("pers_stamm", "pers_verguetung", "pers_urlaub_jahr", "pers_konto_monat", "pers_export_staende"):
            c15.execute(f"CREATE TABLE IF NOT EXISTS {tb} (x TEXT)")
            c15.execute(f"INSERT INTO {tb} VALUES (?)", (MARKE,))
        c15.commit(); c15.close()
        os.makedirs(os.path.join(daten, "personal_export", "u1"), exist_ok=True)
        open(os.path.join(daten, "personal_export", "u1", "Personalexport_2026-11_Stand1_VORLAEUFIG.zip"), "wb").write(MARKE.encode() + b"-personal")
        open(os.path.join(daten, "personal.key"), "wb").write(b"PERSONAL-SCHLUESSEL-" + MARKE.encode())
        e15 = s.erzeugen("test")
        melde("S15", "AP11: Sicherung mit Personaldaten gelingt", e15["erfolg"], e15["fehler"])
        klar15 = s.entschluesseln(open(s.paket_pfad(e15["id"]), "rb").read(), STARK)
        with tarfile.open(fileobj=io.BytesIO(klar15), mode="r:gz") as t15:
            namen15 = t15.getnames()
            tmp15 = tempfile.mkdtemp(dir=arbeit)
            t15.extractall(tmp15)
        melde("S15b", "AP11: Personalexport-Stände liegen im Paket", any(n_.endswith("personal_export/u1/Personalexport_2026-11_Stand1_VORLAEUFIG.zip") for n_ in namen15))
        dbp = [n_ for n_ in namen15 if n_.endswith("bestellsystem.db")]
        fehl15 = []
        if dbp:
            c16 = sqlite3.connect(os.path.join(tmp15, dbp[0]))
            for tb in ("pers_stamm", "pers_verguetung", "pers_urlaub_jahr", "pers_konto_monat", "pers_export_staende"):
                try:
                    if c16.execute(f"SELECT COUNT(*) FROM {tb} WHERE x=?", (MARKE,)).fetchone()[0] != 1:
                        fehl15.append(tb)
                except Exception:
                    fehl15.append(tb)
            c16.close()
        else:
            fehl15 = ["keine Datenbank im Paket"]
        melde("S15c", "AP11: Personaltabellen kommen mit ihren Zeilen zurück", not fehl15, str(fehl15))
        melde("S15d", "AP11: personal.key (Schlüssel für die Vergütung) liegt NICHT im Paket – er wird getrennt gesichert",
              not any(n_.endswith("personal.key") for n_ in namen15) and b"PERSONAL-SCHLUESSEL" not in klar15)
        # 16 AP11-Nachbesserung: gemeinsame Schlüsselsicherung, Wiederherstellung mit künstlichen Schlüsseln, fehlender Schlüssel = kritisch
        from cryptography.fernet import Fernet
        k_pers, k_zug, k_app = Fernet.generate_key(), Fernet.generate_key(), b"KUENSTLICHES-APP-GEHEIMNIS-" + MARKE.encode()
        pfade16 = {"personal.key": os.path.join(daten, "personal.key"), "zugang.key": os.path.join(daten, "zugang.key"), "app_secret": os.path.join(daten, "app_secret")}
        for nm_, inh_ in (("personal.key", k_pers), ("zugang.key", k_zug), ("app_secret", k_app)):
            open(pfade16[nm_], "wb").write(inh_)
        token16 = Fernet(k_pers).encrypt(b"1250").decode()
        c17 = sqlite3.connect(os.path.join(daten, "bestellsystem.db"))
        c17.execute("DROP TABLE IF EXISTS pers_verguetung")
        c17.execute("CREATE TABLE pers_verguetung (id INTEGER PRIMARY KEY, betrag_enc TEXT)")
        c17.execute("INSERT INTO pers_verguetung (betrag_enc) VALUES (?)", (token16,))
        c17.commit(); c17.close()
        wirk = {"k": k_pers}
        s.schluessel_quellen_setzen([{"name": n_, "pfad": pfade16[n_], "beschreibung": "künstlich", "benoetigt": (lambda: True)} for n_ in pfade16])
        def lesen16(tok):
            if not os.path.isfile(pfade16["personal.key"]):
                raise RuntimeError("Schlüssel fehlt")
            return Fernet(open(pfade16["personal.key"], "rb").read().strip()).decrypt(tok.encode())
        s.PERSONAL_LESETEST = lesen16
        z16 = s.schluessel_zustand()
        melde("S16", "Schlüsselzustand: alle drei Schlüssel (personal.key, zugang.key, app_secret) erkannt, nichts kritisch, Fingerabdruck sichtbar", len(z16) == 3 and not s.schluessel_kritisch() and all(len(z["fingerabdruck"]) == 8 for z in z16))
        sk_daten, sk_name, sk_gef = s.schluessel_sicherung("Zebra-Lampe-Wolke-77-Tinte")
        melde("S16b", "Schlüsselpaket enthält alle drei Schlüssel plus Wiederherstellungsliste und ist ohne Kennwort unlesbar",
              sorted(sk_gef) == ["app_secret", "personal.key", "zugang.key"] and k_pers not in sk_daten and fehlt_wirft(lambda: s.entschluesseln(sk_daten, "falsches-Kennwort-123456")))
        klar16 = s.entschluesseln(sk_daten, "Zebra-Lampe-Wolke-77-Tinte")
        with tarfile.open(fileobj=io.BytesIO(klar16), mode="r:gz") as t16:
            liste16 = t16.extractfile("WIEDERHERSTELLUNG.txt").read().decode()
        melde("S16c", "Wiederherstellungsliste nennt Schlüsselnamen, Fingerabdrücke und Umgebungsvariablen – ohne Schlüsselwerte",
              "personal.key" in liste16 and "SICHERUNG_KENNWORT" in liste16 and k_pers.decode() not in liste16 and MARKE not in liste16.replace("SICHERUNG", ""))
        # Verlust: Schlüssel weg → kritisch, Prüfwiederherstellung meldet unlesbare Vergütung, kein Schlüssel wird neu angelegt
        os.remove(pfade16["personal.key"])
        kr = s.schluessel_kritisch()
        melde("S16d", "Fehlender, aber nötiger Schlüssel wird als kritischer Wiederherstellungsfehler gemeldet (Status + Meldung)",
              len(kr) == 1 and "personal.key" in kr[0] and s.status()["schluessel_kritisch"] == kr and any(z["kritisch"] for z in s.status()["schluessel"]))
        e16 = s.erzeugen("test")
        pw16 = s.pruefwiederherstellung(e16["id"], STARK) if e16["erfolg"] else {"pruefungen": []}
        verg16 = [p_ for p_ in pw16["pruefungen"] if p_[0].startswith("Vergütungsdaten")]
        melde("S16e", "Prüfwiederherstellung ohne Schlüssel: Vergütungsdaten als NICHT lesbar (kritisch) erkannt; es entsteht keine neue Schlüsseldatei",
              bool(verg16) and not verg16[0][1] and not os.path.exists(pfade16["personal.key"]), str(verg16))
        # Zurückspielen aus dem Schlüsselpaket
        gelegt = s.schluessel_zurueckspielen(sk_daten, "Zebra-Lampe-Wolke-77-Tinte", pfade16)
        melde("S16f", "Schlüssel aus dem Paket zurückgelegt: nur die fehlende Datei, Rechte 600, vorhandene gleiche Dateien unverändert", gelegt == ["personal.key"] and oct(os.stat(pfade16["personal.key"]).st_mode & 0o777) == "0o600")
        pw16b = s.pruefwiederherstellung(s.erzeugen("test")["id"], STARK)
        verg16b = [p_ for p_ in pw16b["pruefungen"] if p_[0].startswith("Vergütungsdaten")]
        melde("S16g", "Vollständige Wiederherstellung: Datenbank aus dem Paket + Schlüssel aus dem Schlüsselpaket → Vergütung wieder entschlüsselbar (1250)",
              bool(verg16b) and verg16b[0][1] and lesen16(token16) == b"1250", str(verg16b))
        open(pfade16["personal.key"], "wb").write(Fernet.generate_key())
        melde("S16h", "Ein abweichender vorhandener Schlüssel wird nie stillschweigend überschrieben",
              "nicht überschrieben" in str(fehlt_wirft(lambda: s.schluessel_zurueckspielen(sk_daten, "Zebra-Lampe-Wolke-77-Tinte", pfade16), meldung=True)))
        open(pfade16["personal.key"], "wb").write(k_pers)
        os.remove(pfade16["app_secret"]); os.remove(pfade16["zugang.key"])
    finally:
        shutil.rmtree(arbeit, ignore_errors=True)
    n, ok = len(ergebnisse), sum(ergebnisse)
    print(f"\n==== {ok} von {n} Prüfungen bestanden ====")
    return 0 if ok == n else 1


if __name__ == "__main__":
    sys.exit(main())
