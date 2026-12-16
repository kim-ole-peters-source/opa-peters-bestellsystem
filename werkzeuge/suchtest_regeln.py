#!/usr/bin/env python3
"""Regeltest der Suche (Python-Seite suchhilfe.py) und Gleichlauf mit static/suche.js (über Node). Keine Datenbank, kein Server."""
import json
import os
import subprocess
import sys
import tempfile

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HIER)
import suchhilfe as s  # noqa: E402

ok = alle = 0


def melde(n, text, gut, info=""):
    global ok, alle
    alle += 1
    ok += bool(gut)
    print(f"{n:5} {'OK    ' if gut else 'FEHLER'} {text}" + ("" if gut else f"   {info}"))


NAMEN = ["Weizenmehl Type 550", "Dinkelmehl Type 630", "Mandelmehl", "Roggenvollkornmehl", "Mehl glutenfrei", "Vanille Schoten", "Haselnuss gemahlen",
         "Süßrahmbutter", "Straßburger Käse", "Karamellsoße", "Flasche Wasser", "Frische Sahne", "Zucker fein", "Mehlmischung Brot"]


def finde(q):
    return [n for n in NAMEN if s.passt(n, q)]


melde("R1", "Teilwort am Anfang/Mitte/Ende: „mehl“ findet alle Mehlsorten", set(finde("mehl")) >= {"Weizenmehl Type 550", "Dinkelmehl Type 630", "Mandelmehl", "Roggenvollkornmehl", "Mehl glutenfrei", "Mehlmischung Brot"}, finde("mehl"))
melde("R2", "„mehl“ findet nicht Karamellsoße/Flasche (Tippfehler-Regel streng)", "Karamellsoße" not in finde("mehl") and "Flasche Wasser" not in finde("frische"), finde("mehl"))
melde("R3", "Groß-/Kleinschreibung egal", finde("MEHL") == finde("mehl") == finde("MeHl"))
melde("R4", "Umlaute/ß: ae/oe/ue/ss", "Süßrahmbutter" in finde("suessrahm") and "Süßrahmbutter" in finde("süssrahm") and "Straßburger Käse" in finde("strassburger kaese"))
melde("R5", "Mehrere Begriffe, Reihenfolge egal", finde("mehl 550") == finde("550 mehl") == ["Weizenmehl Type 550"], (finde("mehl 550"), finde("550 mehl")))
melde("R6", "Bindestriche/Leerzeichen bei Nummern: MH-101 = MH 101 = mh101", s.falten("MH-101").replace(" ", "") == s.falten("mh 101").replace(" ", "") == "mh101")
melde("R7", "Tippfehler Vanile/Haselnus/Weiznmehl", "Vanille Schoten" in finde("vanile") and "Haselnuss gemahlen" in finde("haselnus") and "Weizenmehl Type 550" in finde("weiznmehl"), (finde("vanile"), finde("haselnus"), finde("weiznmehl")))
melde("R8", "Vertauschte Buchstaben: Weizenmhel", "Weizenmehl Type 550" in finde("weizenmhel"))
melde("R9", "Kein Treffer bei Unsinn", finde("qqqxyz") == [])
melde("R10", "Kommazahlen: 2,5 = 2.5", s.falten("2,5 kg") == s.falten("2.5 kg"))
# Rang
r = s.rangliste(NAMEN, "mehl", lambda n: (n, "", ""))
melde("R11", "Relevanz: Wortanfang (Mehl …) vor Mitte/Ende, danach alphabetisch", r[:2] == ["Mehl glutenfrei", "Mehlmischung Brot"] and r.index("Dinkelmehl Type 630") < r.index("Weizenmehl Type 550"), r[:6])
r2 = s.rangliste(["Mehlmischung", "Mehl", "Weizenmehl"], "mehl", lambda n: (n, "", ""))
melde("R12", "Exakter Name vor Wortanfang vor Mitte", r2 == ["Mehl", "Mehlmischung", "Weizenmehl"], r2)
r3 = s.rangliste([("Zucker", "", "A-1"), ("A-10 Salz", "", "")], "a1", lambda e: e)
melde("R13", "Artikelnummer exakt vor Treffern anderswo", r3[0][0] == "Zucker", r3)
r4 = s.rangliste(["Haselnuss", "Haselnuss gemahlen", "Haselnuesse"], "haselnus", lambda n: (n, "", ""))
melde("R14", "Exakte Teilworttreffer werden nicht von ähnlichen verdrängt", r4[:2] == ["Haselnuss", "Haselnuss gemahlen"], r4)
r5 = s.rangliste([("Sahne", "Lieferant Mehlmühle", ""), ("Weizenmehl", "", "")], "mehl", lambda e: e)
melde("R15", "Treffer nur in weiteren Feldern kommen nach Namenstreffern", r5[0][0] == "Weizenmehl", r5)
# Gleichlauf mit JS
fälle = [("mehl", n) for n in NAMEN] + [("550 mehl", n) for n in NAMEN] + [("vanile", n) for n in NAMEN] + [("weiznmehl", n) for n in NAMEN] + [("suessrahm", n) for n in NAMEN] + [("strassburger", n) for n in NAMEN]
js = """
const fs=require('fs'); global.window={}; global.document={readyState:'complete',addEventListener(){},querySelectorAll(){return[]},body:null};
eval(fs.readFileSync(process.argv[2],'utf8')); const f=JSON.parse(fs.readFileSync(process.argv[3],'utf8'));
console.log(JSON.stringify(f.map(([q,n])=>[window.opSuche.passt(n,q)?1:0, window.opSuche.bewerten(n,'','',q)])));
"""
with tempfile.TemporaryDirectory() as d:
    open(os.path.join(d, "t.js"), "w").write(js)
    json.dump(fälle, open(os.path.join(d, "f.json"), "w"))
    try:
        aus = subprocess.run(["node", os.path.join(d, "t.js"), os.path.join(HIER, "static", "suche.js"), os.path.join(d, "f.json")], capture_output=True, text=True, timeout=60)
        erg = json.loads(aus.stdout)
        py = [[1 if s.passt(n, q) else 0, s.rang(n, "", "", q)] for q, n in fälle]
        diff = [(fälle[i], erg[i], py[i]) for i in range(len(fälle)) if erg[i] != py[i]]
        melde("R16", f"Browser- und Server-Regeln liefern gleiche Ergebnisse ({len(fälle)} Fälle)", not diff, diff[:3] or aus.stderr[:200])
    except Exception as e:
        melde("R16", "Gleichlauf JS/Python", False, e)
print(f"\nErgebnis: {ok}/{alle} bestanden")
sys.exit(0 if ok == alle else 1)
