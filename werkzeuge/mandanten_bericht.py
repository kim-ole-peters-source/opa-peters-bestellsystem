#!/usr/bin/env python3
"""Erzeugt die verbindliche Liste der noch nicht mandantenbezogenen Abfragen.

Aufruf aus dem Projektverzeichnis:

    python3 werkzeuge/mandanten_bericht.py

Schreibt `docs/MANDANTEN_ABFRAGEN.md`: je Abfrage die Datei, die Funktion, die
Abfrage selbst, das zuständige Arbeitspaket und den Bearbeitungsstand.

Warum automatisch: eine von Hand gepflegte Liste mit über zweihundert
Einträgen ist nach der ersten Änderung falsch. Dieses Werkzeug liest den Code
und schreibt die Liste neu – nach jedem Arbeitspaket einmal ausführen, dann
stimmt der Stand.

Die Liste ist ein Arbeitsplan, **kein Sicherheitsnachweis**. Dass eine Abfrage
hier nicht mehr steht, heißt nur: sie nennt `unternehmen_id`. Ob sie richtig
filtert, zeigt erst der unternehmensübergreifende Zugriffstest.
"""

import ast
import os
import re
import sys
from datetime import datetime

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)

import mandanten as mand  # noqa: E402

DATEIEN = ["app.py", "buchhaltung.py", "kundenbestellungen.py", "belegabgleich.py"]

# AP10: Die Buchhaltung hat eine eigene Datenbankdatei, die genau einem Unternehmen gehört (Einstellung ``mandant_id`` in der Buchhaltungsdatenbank).
# Jede Seite, jeder Download, jeder Export und jede Aktion unter /admin/buchhaltung wird zentral gesperrt, wenn das aktive Unternehmen ein anderes ist
# (verwaltung_ap10.gesperrt, geprüft in app.py vor allem anderen); Hintergrundläufe laufen nur für diese Datei. Das ist KEIN Zeilenfilter je Abfrage –
# die Abfragen bleiben deshalb in der Liste, tragen aber den Stand „zentral abgesichert“. Ein zweites Unternehmen bekommt keine Buchhaltung,
# bis die Trennung vollständig umgesetzt ist. VERBINDLICHER FREIGABEBLOCKER B-6 (docs/FORTSCHRITT.md) – das ist keine erledigte Mandantentrennung.
ZENTRAL_ABGESICHERT = {"AP10"}

# Welches Arbeitspaket welche Tabellen absichert. Quelle: docs/FAHRPLAN.md.
PAKET_JE_TABELLE = {
    # AP03 – Dashboards und Standortansicht
    "cockpit_item_states": "AP03", "cockpit_messages": "AP03",
    # AP04 – Artikel- und Lieferantenstammdaten
    "products": "AP04", "categories": "AP04", "produkt_haendler": "AP04",
    # AP05 – Interne Warenbestellungen
    "orders": "AP05", "order_items": "AP05", "cart_drafts": "AP05",
    "pdf_files": "AP05",
    # AP07 – Kundenaufträge
    "kb_bestellungen": "AP07", "kb_posten": "AP07", "kb_dokumente": "AP07",
    "kb_geloescht": "AP07",
    # AP09 – Rezepturen, Kalkulation, Inventur
    "rezepte": "AP09", "rezept_zutaten": "AP09",
    "inventuren": "AP09", "inventur_posten": "AP09", "inventur_meldungen": "AP09",
    # AP10 – Buchhaltung
    "buchungen": "AP10", "belege": "AP10", "zuordnung": "AP10",
    "positionen": "AP10", "positionen_gelesen": "AP10", "konten": "AP10",
    "lieferanten": "AP10", "quellen": "AP10", "quellen_gesehen": "AP10",
    "quellen_versuche": "AP10", "regeln": "AP10", "gelernt": "AP10",
    "importe": "AP10", "monate": "AP10", "anforderungen": "AP10",
    "uebersprungen": "AP10", "abhol_protokoll": "AP10", "protokoll": "AP10",
    # AP11 – Personal und Zeiterfassung
    "time_entries": "AP11", "time_export_logs": "AP11",
    # AP12 – Benachrichtigungen
    "push_subscriptions": "AP12",
}

MUSTER = re.compile(
    r"(?:SELECT|UPDATE|DELETE\s+FROM)\b[^;\"']*?\b(?:FROM|UPDATE|INTO)\s+([a-z_]+)",
    re.I | re.S,
)
ALLE_TABELLEN = set(mand.MANDANTEN_TABELLEN) | set(mand.MANDANTEN_TABELLEN_BUCHHALTUNG)


def funktionsbereiche(pfad):
    """Zeilenbereiche aller Funktionen und Methoden einer Datei."""
    try:
        baum = ast.parse(open(pfad, encoding="utf-8").read())
    except SyntaxError:
        return []
    bereiche = []
    for knoten in ast.walk(baum):
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
            bereiche.append(
                (knoten.lineno, getattr(knoten, "end_lineno", knoten.lineno), knoten.name)
            )
    return sorted(bereiche, key=lambda b: (b[1] - b[0]))


def funktion_bei(bereiche, zeile):
    """Die innerste Funktion, die diese Zeile enthält."""
    for anfang, ende, name in bereiche:
        if anfang <= zeile <= ende:
            return name
    return "(außerhalb einer Funktion)"


def abfragen_finden():
    treffer = []
    for name in DATEIEN:
        pfad = os.path.join(HIER, name)
        if not os.path.exists(pfad):
            continue
        text = open(pfad, encoding="utf-8").read()
        bereiche = funktionsbereiche(pfad)
        for stueck_anfang, stueck in zerlegen(text):
            for m in MUSTER.finditer(stueck):
                tabelle = m.group(1).lower()
                if tabelle not in ALLE_TABELLEN:
                    continue
                umfeld = stueck[m.start():m.start() + 600]
                if "unternehmen_id" in umfeld:
                    continue
                stelle = stueck_anfang + m.start()
                zeile = text.count("\n", 0, stelle) + 1
                abfrage = " ".join(
                    stueck[m.start():m.start() + 150].split()
                )[:120]
                treffer.append({
                    "datei": name,
                    "zeile": zeile,
                    "funktion": funktion_bei(bereiche, zeile),
                    "tabelle": tabelle,
                    "abfrage": abfrage,
                    "paket": PAKET_JE_TABELLE.get(tabelle, "offen"),
                })
                treffer[-1]["stand"] = "zentral abgesichert" if treffer[-1]["paket"] in ZENTRAL_ABGESICHERT else "offen"
    return treffer


def zerlegen(text):
    """Teilt den Text an Semikolons und Mehrzeilen-Anführungszeichen auf."""
    teile = []
    pos = 0
    for m in re.finditer(r";|\"\"\"|'''", text):
        teile.append((pos, text[pos:m.start()]))
        pos = m.end()
    teile.append((pos, text[pos:]))
    return teile


def bericht_schreiben(treffer):
    je_paket = {}
    for e in treffer:
        je_paket.setdefault(e["paket"], []).append(e)

    zeilen = [
        "# Mandantenbezug der Abfragen – verbindliche Liste",
        "",
        f"**Stand:** {datetime.now().strftime('%d.%m.%Y %H:%M')} · "
        f"**Offene Abfragen:** {sum(1 for t in treffer if t['stand'] == 'offen')} "
        f"(zusätzlich {sum(1 for t in treffer if t['stand'] != 'offen')} Buchhaltungs-Abfragen, die zentral über die Mandantenbindung abgesichert sind)",
        "",
        "Automatisch erzeugt mit `python3 werkzeuge/mandanten_bericht.py`.",
        "Nach jedem Arbeitspaket neu erzeugen, dann stimmt der Stand.",
        "",
        "**Was hier steht:** jede Datenbankabfrage auf eine Tabelle, die einem",
        "Unternehmen gehört, in deren Umgebung `unternehmen_id` nicht vorkommt.",
        "",
        "**Was das bedeutet:** heute kann daraus nichts austreten, weil es nur",
        "ein Unternehmen gibt. Vor dem zweiten Unternehmen muss diese Liste leer",
        "sein – und zusätzlich müssen die unternehmensübergreifenden",
        "Zugriffstests bestanden sein. Die Liste allein ist **kein**",
        "Sicherheitsnachweis: dass eine Abfrage hier fehlt, heißt nur, dass sie",
        "`unternehmen_id` erwähnt.",
        "",
        "**Bearbeitungsstand:** `offen` = noch nicht abgesichert · "
        "`zentral abgesichert` = **nur** eine zentrale Sperre, KEINE erledigte Mandantentrennung (Freigabeblocker B-6): die Buchhaltungsdatei gehört genau einem Unternehmen, jede Adresse und jeder Hintergrundlauf wird für andere Unternehmen gesperrt (kein Zeilenfilter in der Abfrage; getestet in `werkzeuge/ap10test_web.py`, Gruppe T) · "
        "`erledigt` = abgesichert und getestet.",
        "Eine abgesicherte Abfrage verschwindet beim nächsten Erzeugen von",
        "selbst aus der Liste.",
        "",
        "## Überblick je Arbeitspaket",
        "",
        "| Arbeitspaket | Offene Abfragen | Betroffene Tabellen |",
        "|---|---:|---|",
    ]
    for paket in sorted(je_paket):
        eintraege = je_paket[paket]
        tabellen = sorted({e["tabelle"] for e in eintraege})
        zusatz = " (zentral abgesichert)" if paket in ZENTRAL_ABGESICHERT else ""
        zeilen.append(
            f"| {paket}{zusatz} | {len(eintraege)} | {', '.join(tabellen)} |"
        )
    zeilen += ["", f"| **Summe** | **{len(treffer)}** | |", ""]

    for paket in sorted(je_paket):
        eintraege = sorted(je_paket[paket], key=lambda e: (e["datei"], e["zeile"]))
        zeilen += [
            f"## {paket} – {len(eintraege)} Abfragen",
            "",
            "| Datei | Zeile | Funktion | Tabelle | Abfrage | Stand |",
            "|---|---:|---|---|---|---|",
        ]
        for e in eintraege:
            abfrage = e["abfrage"].replace("|", "\\|")
            zeilen.append(
                f"| `{e['datei']}` | {e['zeile']} | `{e['funktion']}` | "
                f"`{e['tabelle']}` | `{abfrage}` | {e['stand']} |"
            )
        zeilen.append("")

    zeilen += [
        "---",
        "",
        "*Erzeugt von `werkzeuge/mandanten_bericht.py`. Nicht von Hand ändern –",
        "die Datei wird beim nächsten Lauf überschrieben.*",
    ]
    ziel = os.path.join(HIER, "docs", "MANDANTEN_ABFRAGEN.md")
    with open(ziel, "w", encoding="utf-8") as f:
        f.write("\n".join(zeilen) + "\n")
    return ziel, len(treffer), je_paket


if __name__ == "__main__":
    gefunden = abfragen_finden()
    ziel, anzahl, je_paket = bericht_schreiben(gefunden)
    print(f"{anzahl} offene Abfragen -> {os.path.relpath(ziel, HIER)}")
    for paket in sorted(je_paket):
        print(f"  {paket}: {len(je_paket[paket])}")
