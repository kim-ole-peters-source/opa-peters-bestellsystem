#!/usr/bin/env python3
"""Erzeugt docs/ANFORDERUNGSMATRIX.md: JEDE einzeln nummerierte Anforderung des Pflichtenhefts mit Stand und Nachweis.

Ehrlichkeit vor Vollständigkeit: Der Nachweis ist je Anforderung der Prüfumfang des zuständigen Arbeitspakets (Testprogramme, siehe
docs/TESTPROTOKOLL.md). Eine Zeile-für-Zeile-Zuordnung zu einzelnen Testfällen gibt es nicht; Punkte, die nur Sie am Gerät, am
Papier oder am echten Server beurteilen können, sind ausdrücklich als solche markiert – sie gelten NICHT als bestanden.

Aufruf:  python3 werkzeuge/anforderungsmatrix.py      (schreibt docs/ANFORDERUNGSMATRIX.md)
"""
import os
import re
import sys

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUELLE = os.path.join(HIER, "docs", "PFLICHTENHEFT.md")
ZIEL = os.path.join(HIER, "docs", "ANFORDERUNGSMATRIX.md")

SUITEN = {
    "AP01": "Dokumentenprüfung (AP01_BESTANDSAUFNAHME.md)",
    "AP02": "sicherheitstest, sicherungstest, ap13test_web, ap13_zugangspruefung",
    "AP03": "oberflaechentest (Bildschirmfotos)",
    "AP04": "stammdatentest (gegen beide alten Stände)",
    "AP05": "bestelltest, bestellmessung",
    "AP06": "shoptest, shoptest_web",
    "AP07": "auftragstest, auftragstest_web, nachbesserungstest, ap13_ende_zu_ende (E1, E3)",
    "AP08": "produktionstest, produktionstest_web, ap13_ende_zu_ende (E1–E3)",
    "AP09": "ap09test, ap09test_web, ap09nachbesserungstest, ap13_ende_zu_ende (E4)",
    "AP10": "buchhaltung_entfernt_test",
    "AP11": "ap11test, ap11test_web, ap13_ende_zu_ende (E6, E7)",
    "AP12": "ap12test_web, ap13test_web, ap13_standortfilter_web",
    "AP13": "ap13test_web, ap13_standortfilter_web, ap13_system_web, ap13_ende_zu_ende, ap13_rueckrollen, ap13_zugangspruefung",
}
GERAET = re.compile(r"\b(iPhone|iPad|MacBook|Tablet|Handy|mobil|Druck|A4|PDF|Papier|Bildschirm|Optik|Design)\b", re.I)
SERVER = re.compile(r"(produktiv|Produktivserver|Serverstand|echte[nr]? (Daten|Rechnungen|Postfach|Push)|DATEV|GoBD|Veröffentlichung|Smoke|Überwachung|WordPress)", re.I)

# Ausdrückliche Einzelfälle (Nr. -> (Stand, Nachweis/Grenze)); alles andere folgt den Regeln unten.
EINZEL = {
    "AP06-reservierung": None,
    "AP13-6": ("OFFEN – Betreiber", "Geräte-Test nur durch Sie möglich; Browsertests mit Bildschirmgrößen von Handy/Tablet liefen (oberflaechentest), echte Geräte nicht"),
    "AP13-9": ("OFFEN – Freigabe", "Wird erst mit Ihrer Freigabe und Serverzugang ausgeführt; Voraussetzungen siehe AP13_ABSCHLUSS.md (Freigabe-Checkliste)"),
    "AP13-8": ("umgesetzt + Test", "ap13_rueckrollen (Programm zurück, Datenbank bleibt, 23 Prüfungen) und Rückroll-Plan in docs/WIEDERHERSTELLUNG.md"),
    "AP13-7": ("umgesetzt + Test", "stammdatentest (Zählstände vor/nach), Zählstände je Migration in docs/AP13_ABSCHLUSS.md; echte Daten nie gesehen"),
    "AP13-2": ("umgesetzt + Test", "ap13_ende_zu_ende E1–E4, E6, E7 (E5 Buchhaltung entfallen); die Szenarien „E-Mail-Zuordnung“ laufen nur mit künstlichen Mails"),
    "AP13-4": ("eingehalten", "alle Tests nur mit künstlichen Daten (Marken, anonymisierung_pruefen.py)"),
    "AP13-10": ("umgesetzt", "Anleitungen in docs/ (Bedienung, Standort, Betrieb, Wiederherstellung, Testumgebung)"),
    "AP13-11": ("umgesetzt", "docs/AP13_ABSCHLUSS.md und docs/TESTPROTOKOLL.md"),
}
AP12_PUSH = ("simuliert; echt OFFEN", "Web-Push nur mit simulierten Zustellungen getestet (ap12test_web); echte Zustellung braucht Push-Schlüssel und Ihre Freigabe")
AP06_WP = ("OFFEN – Plugin/Entscheidung", "Shop bleibt AUS. Das tatsächliche Reservierungssystem der Internetseite ist ohne Plugin-Export nicht lesbar; Preise/Bestand sind Betreiberentscheidung (AP13_ABSCHLUSS.md, Abschnitt Vitrinenpreise)")


def zeilen():
    kreis = ""
    for z in open(QUELLE, encoding="utf-8"):
        if z.startswith("## ") or z.startswith("### "):
            kreis = z.strip("# \n")
        m = re.match(r"\|\s*([A-Z]{1,2}\d{1,2}(?:-\d+)?|AP\d\d-\d+|FB\d+)\s*\|\s*(.+?)\s*\|(?:\s*(.*?)\s*\|)?\s*$", z)
        if m and not m.group(1).startswith("Nr"):
            yield kreis, m.group(1), m.group(2)


def bewerte(nr, text):
    if nr in EINZEL and EINZEL[nr]:
        return EINZEL[nr]
    if nr.startswith("AP"):
        ap = nr[:4]
        suite = SUITEN.get(ap, "")
        if ap == "AP10":
            return ("aufgehoben (Betreiber, 29.12.2026)", f"{suite}; Bereich entfernt, Datenbestand bleibt erhalten")
        if ap == "AP12" and re.search(r"Push|Zustell|Gerät", text):
            return AP12_PUSH
        if ap == "AP06" and re.search(r"WordPress|Reservier|Vitrine|Preis|Bestand|Gerät", text):
            return AP06_WP
        if GERAET.search(text) and ap in ("AP03", "AP05", "AP13"):
            return ("umgesetzt + Test; Sichtprüfung durch Sie", f"{suite}; Aussehen, Druck und Bedienung auf echten Geräten kann nur der Betreiber beurteilen")
        if SERVER.search(text) and ap in ("AP13", "AP02"):
            return ("teilweise – echte Umgebung fehlt", f"{suite}; mit echtem Server/echten Daten nie ausgeführt")
        return ("umgesetzt + Test", suite)
    if nr.startswith("A") and nr[1:].isdigit():
        return ("erhalten (Regressionstest)", "bestelltest, ap09test, ap11test, auftragstest, produktionstest, stammdatentest; Altbestand bleibt in den Tabellen")
    if nr.startswith("N") and nr[1:].isdigit():
        return ("bewusst NICHT gebaut", "kein Modul, keine Seite; Stichwortsuche im Code und AP13_ABSCHLUSS.md (Konsolidierung)")
    if nr.startswith("NB"):
        if nr == "NB2":
            return ("teilweise – Sperre ja, volle Trennung nein", SUITEN["AP02"] + "; weitere Unternehmen bleiben gesperrt, die Sperre ist KEINE vollständige Mandantentrennung (Befund B-6)")
        return ("umgesetzt + Test", SUITEN["AP02"] + " (Nachbesserung zur bedingten Abnahme AP02)")
    if nr.startswith(("G", "E", "B", "FB")):
        return ("Verfahrensregel – eingehalten", "CLAUDE.md, Commit-Verlauf (ein Commit je Änderung), docs/FORTSCHRITT.md, Freigaben nur durch Sie")
    return ("?", "")


def main():
    zl = list(zeilen())
    stat = {}
    out = ["# Anforderungsmatrix – jede einzeln nummerierte Anforderung", "",
           "Erzeugt mit `python3 werkzeuge/anforderungsmatrix.py` aus `docs/PFLICHTENHEFT.md`. **Nicht von Hand ändern.**", "",
           "**So ist die Spalte „Nachweis“ zu lesen:** angegeben ist der Prüfumfang des zuständigen Arbeitspakets (Testprogramme, Ergebnisse in",
           "`docs/TESTPROTOKOLL.md`). Es gibt **keine** Zuordnung jeder Anforderung zu einem einzelnen Testfall – das wäre eine Behauptung, die nicht",
           "belegt ist. Alles, was nur Sie am Gerät, am Papier oder am echten Server beurteilen können, steht als „OFFEN“ oder „Sichtprüfung durch Sie“ da",
           "und gilt **nicht** als bestanden. „K“ = nur mit künstlichen Daten geprüft; mit echten Betriebsdaten wurde nichts geprüft.", "",
           "| Nr. | Bereich | Anforderung (Anfang) | Stand | Nachweis / Grenze |", "|---|---|---|---|---|"]
    for kreis, nr, text in zl:
        stand, nachweis = bewerte(nr, text)
        stat[stand] = stat.get(stand, 0) + 1
        kurz = text.replace("|", "/")[:110] + ("…" if len(text) > 110 else "")
        out.append(f"| {nr} | {kreis[:28]} | {kurz} | {stand} | {nachweis.replace('|', '/')} |")
    out += ["", "## Zusammenfassung", "", f"Anforderungen insgesamt: **{len(zl)}**", "", "| Stand | Anzahl |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in sorted(stat.items(), key=lambda x: -x[1])]
    open(ZIEL, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(f"{len(zl)} Anforderungen -> {ZIEL}")
    for k, v in sorted(stat.items(), key=lambda x: -x[1]):
        print(f"  {v:4}  {k}")


if __name__ == "__main__":
    sys.exit(main())
