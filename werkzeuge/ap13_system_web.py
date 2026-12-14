#!/usr/bin/env python3
"""AP13: Verwaltungsseite „System“ (Versionsanzeige) und Aktualisierungswunsch der Entwicklungsinstanz. Nur künstliche Daten.
Aufruf:  python3 werkzeuge/ap13_system_web.py
"""
import json
import os
import shutil
import signal
import subprocess
import sys

os.environ.setdefault("LASTTEST_PORT", "8793")
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge"))
sys.path.insert(0, HIER)
import lasttest as lt  # noqa: E402
import ap12test_web as T  # noqa: E402

DATEN = "/tmp/op-ap13-system"
T.DATEN, T.DB, T.BH = DATEN, DATEN + "/bestellsystem.db", DATEN + "/buchhaltung/buchhaltung.db"
melde = T.melde
SHA = "0123456789abcdef0123456789abcdef01234567"


def lauf(test_modus):
    shutil.rmtree(DATEN, ignore_errors=True)
    os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    umg = {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""}
    umg["TEST_MODUS"] = "1" if test_modus else ""
    pr = lt.starten(HIER, DATEN, umg)
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        chef, _ = T.anmelden("chef@example.invalid")
        T.konto("service@example.invalid", "service")
        T.konto("prod@example.invalid", "produktion")
        svc = T.anmelden("service@example.invalid")[0]
        prod = T.anmelden("prod@example.invalid")[0]
        return pr, chef, svc, prod
    except Exception:
        pr.send_signal(signal.SIGTERM)
        raise


def stoppen(pr):
    pr.send_signal(signal.SIGTERM)
    pr.wait(timeout=30)


def main():
    kopf = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HIER, capture_output=True, text=True).stdout.strip()
    # ---------- Entwicklungsinstanz (TEST_MODUS=1)
    pr, chef, svc, prod = lauf(True)
    try:
        st, t, _ = lt.ruf("/admin/system", cookie=chef)
        melde("G1", "Seite „System“ zeigt Programmversion, Arbeitspaket AP13, Betriebsart Entwicklungsinstanz, Zweig und Commit",
              st == 200 and "Programmversion" in t and "AP13" in t and "Entwicklungsinstanz" in t and (kopf in t or not kopf), (st, kopf in t))
        melde("G2", "Ohne Anmeldung und ohne Recht gesperrt (kein Inhalt)", lt.ruf("/admin/system")[0] in (302, 303, 401, 403) and "Programmversion" not in lt.ruf("/admin/system", cookie=svc)[1]
              and "Programmversion" not in lt.ruf("/admin/system", cookie=prod)[1])
        melde("G3", "Noch kein Update: Anzeige „noch keines“", "noch keines" in t, "")
        melde("G4", "Im Menü „Mehr“ der Geschäftsführung vorhanden, bei Produktion nicht", "/admin/system" in lt.ruf("/admin/mehr", cookie=chef)[1] and "/admin/system" not in lt.ruf("/admin/mehr", cookie=prod)[1])
        # ungültige Eingaben
        for bose in ("zzz", "0123", SHA[:-1], SHA + "0", SHA.upper() + "x", SHA[:39] + ";", "$(touch /tmp/PWNED)" + "a" * 21, "../../etc/passwd" + "a" * 24, ""):
            T.senden(chef, "/admin/system/anfordern", {"aktion": "aktualisieren", "sha": bose}, "/admin/system")
        melde("G5", "Ungültige Kennungen (zu kurz/lang, Sonderzeichen, Befehle, Pfade) schreiben keine Anforderung", not os.path.exists(DATEN + "/update/anforderung"), os.listdir(DATEN + "/update") if os.path.isdir(DATEN + "/update") else "")
        T.senden(chef, "/admin/system/anfordern", {"aktion": "root-befehl", "sha": SHA}, "/admin/system")
        melde("G6", "Unbekannte Aktion schreibt nichts", not os.path.exists(DATEN + "/update/anforderung"))
        T.senden(svc, "/admin/system/anfordern", {"aktion": "aktualisieren", "sha": SHA}, "/admin/system")
        T.senden(prod, "/admin/system/anfordern", {"aktion": "aktualisieren", "sha": SHA}, "/admin/system")
        melde("G7", "Konten ohne Recht (Service, Produktion) können nichts anfordern", not os.path.exists(DATEN + "/update/anforderung"))
        st, _, _ = lt.ruf("/admin/system/anfordern", {"aktion": "aktualisieren", "sha": SHA}, cookie=chef)
        melde("G8", "Ohne Formularmarke (CSRF) wird nichts angefordert", not os.path.exists(DATEN + "/update/anforderung"), st)
        T.senden(chef, "/admin/system/anfordern", {"aktion": "aktualisieren", "sha": SHA}, "/admin/system")
        f = DATEN + "/update/anforderung"
        inhalt = open(f).read() if os.path.exists(f) else ""
        melde("G9", "Gültige Kennung: genau eine Anforderungsdatei (Aktion, Kennung, anfordernde Person, Zeit), nur für den Dienstbenutzer lesbar (0600)",
              inhalt.startswith(f"aktion=aktualisieren\nsha={SHA}\nvon=chef@example.invalid\n") and oct(os.stat(f).st_mode & 0o777) == "0o600", inhalt)
        T.senden(chef, "/admin/system/anfordern", {"aktion": "zurueck"}, "/admin/system")
        melde("G10", "Zweite Anforderung wird abgelehnt, solange die erste wartet (Datei unverändert)", open(f).read() == inhalt)
        t2 = lt.ruf("/admin/system", cookie=chef)[1]
        melde("G11", "Seite zeigt die wartende Anforderung", "wartet auf Bearbeitung" in t2)
        os.remove(f)
        T.senden(chef, "/admin/system/anfordern", {"aktion": "zurueck"}, "/admin/system")
        melde("G12", "Rückkehr zum vorherigen Stand: Anforderung ohne Kennung", open(f).read().startswith("aktion=zurueck\n") and "sha=" not in open(f).read())
        os.remove(f)
        # Ergebnis des letzten Laufs wird angezeigt (nur gelesen, Felder geprüft)
        json.dump({"status": "ok", "meldung": "Aktualisiert und Funktionstest bestanden.", "commit": SHA, "commit_vorher": "", "zeit": "2026-12-14 11:00:00", "aktion": "aktualisieren", "x": "UNBEKANNTESFELD"},
                  open(DATEN + "/update/stand.json", "w"))
        t3 = lt.ruf("/admin/system", cookie=chef)[1]
        melde("G13", "Letztes erfolgreiches Update (Zeit) und Ergebnis werden angezeigt, unbekannte Felder ignoriert", "2026-12-14 11:00:00" in t3 and "Funktionstest bestanden" in t3 and "UNBEKANNTESFELD" not in t3)
        open(DATEN + "/update/stand.json", "w").write("{kaputt")
        melde("G14", "Beschädigte Ergebnisdatei: Seite bleibt benutzbar", lt.ruf("/admin/system", cookie=chef)[0] == 200)
        os.remove(DATEN + "/update/stand.json")
        melde("G15", "Hinweisband „TESTBETRIEB“ ist sichtbar", "TESTBETRIEB" in t)
    finally:
        stoppen(pr)
    # ---------- Produktivmodus (kein TEST_MODUS)
    pr, chef, svc, prod = lauf(False)
    try:
        st, t, _ = lt.ruf("/admin/system", cookie=chef)
        melde("G20", "Produktivmodus: Seite zeigt Betriebsart Produktivbetrieb und KEIN Formular zum Aktualisieren", st == 200 and "Produktivbetrieb" in t and "anfordern" not in t and "update.sh" in t)
        T.senden(chef, "/admin/system/anfordern", {"aktion": "aktualisieren", "sha": SHA}, "/admin/system")
        melde("G21", "Produktivmodus: eine Anforderung wird abgelehnt, es entsteht keine Datei", not os.path.exists(DATEN + "/update/anforderung"))
        melde("G22", "Produktivmodus: kein Hinweisband Testbetrieb", "TESTBETRIEB" not in t)
    finally:
        stoppen(pr)
    print(f"\nErgebnis: {sum(T.ERG)}/{len(T.ERG)} bestanden")
    return 0 if all(T.ERG) else 1


if __name__ == "__main__":
    sys.exit(main())
