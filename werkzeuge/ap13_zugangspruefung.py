#!/usr/bin/env python3
"""AP13: Zugangsprüfung aller Adressen. Sammelt jede Adresse (/admin, /api, /standort, /shop ...) aus dem Programmtext und ruft sie
(1) ohne Anmeldung und (2) mit einem Konto ohne Rechte (Rolle service) auf. Erlaubt sind nur Weiterleitung zur Anmeldung, 401, 403, 404, 405
oder 400; jede 200-Antwort mit Verwaltungsinhalt ist ein Befund. Ergebnis: Liste der öffentlichen Adressen und der Befunde. Nur künstliche Daten."""
import os, re, signal, shutil, sys, glob
HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HIER, "werkzeuge")); sys.path.insert(0, HIER)
os.environ.setdefault("LASTTEST_PORT", "8797")
import lasttest as lt
import ap12test_web as T
DATEN = "/tmp/op-ap13-zugang"
T.DATEN, T.DB, T.BH = DATEN, DATEN + "/bestellsystem.db", DATEN + "/buchhaltung/buchhaltung.db"

# Seiten, die absichtlich jedem angemeldeten Konto offenstehen: das eigene Konto (Zwei-Faktor, Sitzungen), die eigenen Meldungen,
# die Suche (Inhalte nach Rechten gefiltert) und das Menü „Mehr“ (nur Kacheln; die Ziele prüfen selbst).
EIGENE_SEITEN = ("/admin", "/admin/", "/admin/zwei-faktor", "/admin/sitzungen", "/admin/benachrichtigungen",
                 "/admin/benachrichtigungen/einstellungen", "/admin/suche", "/admin/mehr")


def adressen():
    gef = set()
    for f in glob.glob(os.path.join(HIER, "*.py")):
        t = open(f, encoding="utf-8").read()
        for m in re.finditer(r'"(/(?:admin|api|standort|shop|kunden|bestellung|auftrag)[A-Za-z0-9_\-/]*)"', t):
            a = m.group(1)
            if len(a) > 1 and not a.endswith("/") or a.count("/") > 1:
                gef.add(a.rstrip("/") or "/")
    return sorted(gef)

def main():
    shutil.rmtree(DATEN, ignore_errors=True); os.makedirs(DATEN)
    lt.DATEN, lt.NOTZUGANG = DATEN, ""
    pr = lt.starten(HIER, DATEN, {"SUCHE_INTERVALL": "2", "BENACHRICHTIGUNG_INTERVALL": "2", "OP_MAIL_KONTEN_DATEI": ""})
    befunde, oeffentlich, n = [], [], 0
    try:
        schl = open(DATEN + "/ersteinrichtung.txt").read().strip()
        _, t, _ = lt.ruf("/admin/ersteinrichtung")
        lt.ruf("/admin/ersteinrichtung", {"schluessel": schl, "name": "Test Betreiber", "email": "chef@example.invalid", "passwort": T.PW, "passwort2": T.PW, "op_merkmal": lt.merkmal(t)})
        T.konto("service@example.invalid", "service")
        svc, _ = T.anmelden("service@example.invalid")
        for a in adressen():
            if a in ("/admin/ersteinrichtung",) or "logout" in a or "abmelden" in a:
                continue
            for wer, ck in (("ohne Anmeldung", None), ("Konto ohne Rechte", svc)):
                st, txt, _ = lt.ruf(a, cookie=ck) if ck else lt.ruf(a)
                n += 1
                if st == 200 and a.startswith(("/admin", "/api/admin")) and "Anmeldung" not in txt[:3000] and "anmelden" not in txt[:3000].lower():
                    if wer == "ohne Anmeldung":
                        befunde.append((wer, a, st))
                    elif a not in EIGENE_SEITEN and "keine Berechtigung" not in txt and "nicht berechtigt" not in txt:
                        befunde.append((wer, a, st))
                elif st == 200 and wer == "ohne Anmeldung" and not a.startswith("/admin"):
                    oeffentlich.append(a)
                if st >= 500:
                    befunde.append((wer, a, st))
    finally:
        pr.send_signal(signal.SIGTERM); pr.wait(timeout=30)
    print(f"{n} Aufrufe, {len(befunde)} Befunde")
    for b in befunde: print("BEFUND", b)
    print("Ohne Anmeldung erreichbar (nicht /admin):", sorted(set(oeffentlich)))
    return 1 if befunde else 0

if __name__ == "__main__":
    sys.exit(main())
