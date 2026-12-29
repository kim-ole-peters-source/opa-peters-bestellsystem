#!/usr/bin/env python3
"""Zentrale (Python) und WordPress (PHP) müssen bei Abholtag, Bestellschluss, Tagesmenge und Rabatt immer dasselbe rechnen.

Teil 1: viele zufällige, wiederholbare Fälle. Teil 2: echte Regeldaten aus einer Wegwerf-Datenbank. Nur künstliche Daten.
Aufruf:  python3 werkzeuge/regelvergleich_test.py [--faelle 3000] [--saat 1]
"""
import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta

HIER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HIER, os.path.join(HIER, "werkzeuge")]
import datenbank as dbk  # noqa: E402
import onlineshop as op  # noqa: E402
import shopregeln as sr  # noqa: E402

OK = N = 0


def pruefe(nr, text, b, d=""):
    global OK, N
    N += 1
    OK += bool(b)
    print(f"  {'OK    ' if b else 'FEHLER'} {nr} {text}" + ("" if b else f"  [{str(d)[:1500]}]"))


def php(faelle):
    a = subprocess.run(["php", os.path.join(HIER, "werkzeuge", "regelvergleich.php")], input=json.dumps(faelle), capture_output=True, text=True, timeout=100)
    if a.returncode or a.stderr:
        raise SystemExit(a.stdout[-500:] + a.stderr[-1500:])
    return json.loads(a.stdout)


def zufallsfall(z):
    start = date(2026, 1, 1) + timedelta(days=z.randrange(700))
    zeit = datetime(start.year, start.month, start.day, z.choice((0, 9, 11, 12, 23)), z.choice((0, 1, 59)))
    tag = lambda: (start + timedelta(days=z.randrange(-3, 25))).isoformat()  # noqa: E731
    produkte = [{"id": i, "wp_id": 100 + i, "art": z.choice(sr.ARTEN), "name": f"P{i}", "vorlauf_tage": z.choice((None, None, 0, 1, 2, 5)), "stueck": z.choice((None, 1, 24)),
                 "varianten": [{"wp_id": 1000 + i, "stueck": z.choice((None, 24, 48))}]} for i in range(1, 5)]
    regeln = []
    for typ in ("menge", "schluss"):
        for art, pid in [(a, None) for a in sr.ARTEN] + [(p["art"], p["id"]) for p in produkte]:
            if z.random() < .5:
                regeln.append((typ, art, pid, "", ""))
            if z.random() < .5:
                a, b = sorted((tag(), tag()))
                if a != b:
                    regeln.append((typ, art, pid, a, b))
            if z.random() < .5:
                t = tag()
                regeln.append((typ, art, pid, t, t))
    z.shuffle(regeln)
    regeln = [{"typ": t, "art": a, "produkt_id": p, "von": v, "bis": b, "menge": z.choice((None, 0, 3, 50, 200)) if t == "menge" else None,
               "vorlauf_tage": z.choice((None, 0, 1, 4)) if t == "schluss" and v else None, "uhrzeit": z.choice((None, "", "12:00", "09:01")) if t == "schluss" else None} for t, a, p, v, b in regeln]
    aktionen = [{"id": 7, "name": "Aktion", "produkte": [1, 2, 3], "von": (zeit + timedelta(days=z.choice((-2, -2, 0, 1)))).strftime("%Y-%m-%dT%H:%M"), "bis": (zeit + timedelta(days=z.choice((0, 3, 3)))).strftime("%Y-%m-%dT%H:%M"),
                 "abhol_von": z.choice(("", tag())), "abhol_bis": z.choice(("", tag())), "vorlauf_tage": z.choice((None, 0, 3)), "uhrzeit": z.choice(("", "12:00"))}]
    rabatte = [{"id": i, "bezeichnung": "", "art": z.choice(sr.ARTEN), "produkte": z.choice(([], [1, 2], [3])), "einheit": z.choice(("stueck", "menge")), "ab_menge": z.choice((1, 2, 5, 48, 251)),
                "prozent": z.choice((5.0, 7.5, 3.33, 10, 100)), "von": z.choice(("", tag())), "bis": z.choice(("", tag()))} for i in range(4)]
    daten = {"produktionstage": z.choice(([], [0, 1, 3, 4], [0, 1, 2, 3, 4, 5, 6], [2])), "vorlauf": {a: z.choice((0, 2, 3, 5)) for a in sr.ARTEN}, "max_tage_voraus": z.choice((10, 60)),
             "ausnahmen": {a: {"frei": sorted({tag() for _ in range(z.randrange(4))}), "zusatz": sorted({tag() for _ in range(z.randrange(3))})} for a in sr.ARTEN},
             "sperren": [{"datum": tag(), "art": z.choice(("", *sr.ARTEN))} for _ in range(z.randrange(4))], "tagesregeln": regeln, "produkte": produkte, "rabatte": rabatte, "aktionen": aktionen}
    korb = [{"wp_id": 100 + (i := z.randrange(1, 5)), "variante": z.choice((0, 1000 + i)), "menge": z.choice((1, 2, 3, 11)), "brutto_cent": z.randrange(1, 90000), "aktion": z.choice((0, 0, 0, 7))} for _ in range(z.randrange(1, 5))]
    belegt = {tag(): {"produkte": {str(i): z.randrange(120) for i in range(1, 5)}, "arten": {a: z.randrange(200) for a in sr.ARTEN}} for _ in range(8)}
    return {"daten": daten, "korb": korb, "zeit": zeit.isoformat(), "tage": [(start + timedelta(days=i)).isoformat() for i in range(-1, 16)], "belegt": belegt}


def python(f):
    d, zeit = f["daten"], datetime.fromisoformat(f["zeit"])
    aktion, zeilen = {**d["aktionen"][0], "status": "freigegeben"}, []
    for k in f["korb"]:
        p = next(p for p in d["produkte"] if p["wp_id"] == k["wp_id"])
        if k["aktion"] and (p["id"] not in aktion["produkte"] or sr.aktion_stand(aktion, zeit) != "aktiv"):
            return None
        zeilen.append({"produkt_id": p["id"], "art": p["art"], "name": p["name"], "menge": k["menge"], "vorlauf_eigen": p["vorlauf_tage"], "vorlauf_tage": 0, "brutto_cent": k["brutto_cent"],
                       "stueck_je": sr.stueck_je_einheit(p, p["varianten"] if k["variante"] else []), "rabatt_cent": 0, "rabatt_text": "", "anreiz": "", "aktion": aktion if k["aktion"] else None})
    dat = date.fromisoformat
    belegt = {t: {"produkte": {int(i): n for i, n in b["produkte"].items()}, "arten": b["arten"]} for t, b in f["belegt"].items()}

    def grund(t):
        if dat(t) > zeit.date() + timedelta(days=d["max_tage_voraus"]):
            return "Dieser Tag liegt zu weit in der Zukunft."
        for z in zeilen:
            ok, g = sr.tag_erlaubt(d["tagesregeln"], z, dat(t), zeit, d["produktionstage"], {dat(s["datum"]) for s in d["sperren"] if s["art"] in ("", z["art"])},
                                   {dat(x) for x in d["ausnahmen"][z["art"]]["frei"]}, {dat(x) for x in d["ausnahmen"][z["art"]]["zusatz"]}, d["vorlauf"][z["art"]])
            if not ok:
                return g
        return sr.menge_frei(d["tagesregeln"], zeilen, dat(t), belegt)[1]
    alle = ((zeit.date() + timedelta(days=i)).isoformat() for i in range(1, d["max_tage_voraus"] + 1))
    ergebnis = {"tage": [grund(t) for t in f["tage"]], "naechster": next((t for t in alle if not grund(t)), "")}
    sr.gruppenrabatte([{**r, "produktart": r["art"], "produkte": json.dumps(r["produkte"]), "zaehlweise": "gruppe", "aktiv": 1} for r in d["rabatte"]], zeilen, zeit.date())
    return {**ergebnis, "rabatte": [z["rabatt_cent"] for z in zeilen]}


def aus_datenbank():
    ordner = tempfile.mkdtemp()
    op.DB_PFAD = os.path.join(ordner, "t.db")
    op.struktur()
    return dbk.verbinden(op.DB_PFAD)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--faelle", type=int, default=3000)
    a.add_argument("--saat", type=int, default=1)
    a = a.parse_args()
    z = random.Random(a.saat)
    faelle = [zufallsfall(z) for _ in range(a.faelle)]
    hier, dort = [python(f) for f in faelle], php(faelle)
    falsch = [(f, h, d) for f, h, d in zip(faelle, hier, dort) if h != d]
    pruefe("V1", f"{a.faelle} Zufallsfälle: gleiche Tage, gleiche Gründe, gleicher nächster Tag, gleicher Rabatt", not falsch, (len(falsch), falsch[0][1:] if falsch else ""))
    voll = [h for h in hier if h]
    gruende = {t.split("“")[-1] for h in voll for t in h["tage"]}
    pruefe("V2", "die Fälle sind aussagekräftig: jeder Grund, freie Tage, Rabatte und abgelehnte Aktionen kommen vor", len(gruende) >= 9 and any(any(h["rabatte"]) for h in voll) and len(voll) < len(hier), gruende)

    con = aus_datenbank()
    torte = op.produkt_speichern(con, 1, {"name": "Torte", "art": "torte", "preis": "30,00", "sichtbar": "1", "wp_id": "101", "optionen_text": "[Größe] wahl pflicht\n15 cm | 0 | Woo 1011\n20 cm | 8,00 | Woo 1012"})
    box = op.produkt_speichern(con, 1, {"name": "Box", "art": "praline", "preis": "45,00", "sichtbar": "1", "wp_id": "201", "stueck": "24"})
    heute = date(2026, 12, 14)
    zeit = datetime(2026, 12, 14, 12, 0)
    for r in ({"typ": "schluss", "art": "torte", "uhrzeit": "12:00"}, {"typ": "menge", "art": "praline", "menge": "40"}, {"typ": "menge", "produkt_id": torte, "von": "2026-12-22", "menge": "1"},
              {"typ": "schluss", "art": "praline", "von": "2026-12-20", "bis": "2026-12-31", "vorlauf_tage": "6"}):
        sr.regel_speichern(con, 1, r)
    op.sperrtage_setzen(con, 1, ["2026-12-24", "2026-12-25"], "torte")
    op.ausnahme_setzen(con, 1, "2026-12-21", "frei")
    sr.rabattgruppe_speichern(con, 1, {"produktart": "praline", "ab_menge": "48", "prozent": "5", "einheit": "stueck"})
    o = op.produkt_laden(con, 1, produkt_id=torte)["gruppen"][0]["optionen"][1]["id"]
    korb = [{"p": torte, "m": 2, "o": [o]}, {"p": box, "m": 2, "o": []}]
    tage = [heute + timedelta(days=i) for i in range(-1, 45)]
    daten = json.loads(json.dumps(sr.regeldaten(con, 1)))
    for nr, auswahl in (("V3", korb[:1]), ("V4", korb[1:]), ("V5", korb)):
        b = op.preis_berechnen(con, 1, auswahl, heute, zeit=zeit)
        soll = [op.tag_pruefen(con, 1, b, t, heute, zeit=zeit)[1] for t in tage]
        wp = [{"wp_id": 101, "variante": 1012, "menge": 2, "brutto_cent": 7600} if k["p"] == torte else {"wp_id": 201, "variante": 0, "menge": 2, "brutto_cent": 9000} for k in auswahl]
        ist = php([{"daten": daten, "korb": wp, "zeit": zeit.isoformat(), "tage": [t.isoformat() for t in tage], "belegt": {}}])[0]
        pruefe(nr, "echte Regeldaten der Zentrale: alle 46 Tage und Rabatt gleich", ist["tage"] == soll and ist["rabatte"] == [x["rabatt_cent"] for x in b["zeilen"]], (soll, ist))
    con.close()
    print(f"{OK}/{N}")
    return 0 if OK == N else 1


if __name__ == "__main__":
    sys.exit(main())
