"""Gemeinsame Bausteine für durchsuchbare Auswahlfelder (Browserseite: static/suche.js, ``opSuche.auswahl``).

Ein Auswahlfeld bleibt technisch ein ``<select>``: übermittelt wird immer die interne ID. Hier wird nur geliefert, was die
Suche braucht: je Option ein Text, durchsuchbare Zusatzwörter (``data-suche``), eine Zusatzzeile (``data-info``) und Nummern
(``data-nummer``). Es werden **keine** Daten ausgegeben, die die aufrufende Seite nicht ohnehin schon anzeigt – Einkaufspreise
nur mit ``mit_preis=True`` (der Aufrufer prüft das Recht).
"""
import html
import re


def esc(x):
    return html.escape("" if x is None else str(x), quote=True)


def bezugsinfo(con, uid):
    """{product_id: ([Lieferant, …], [Artikelnummer, …])} für alle Artikel des Unternehmens in einer Abfrage."""
    erg = {}
    for z in con.execute("SELECT product_id, haendler, artikelnummer FROM produkt_haendler WHERE unternehmen_id=?", (uid,)):
        liefer, nummern = erg.setdefault(z["product_id"], ([], []))
        if z["haendler"] and z["haendler"] not in liefer:
            liefer.append(z["haendler"])
        if z["artikelnummer"] and z["artikelnummer"] not in nummern:
            nummern.append(z["artikelnummer"])
    return erg


def artikel_option(p, bezug, mit_preis=False, wert=None, gewaehlt=False, geld=None, ohne_preis_hinweis=False):
    """Eine <option> für einen Artikel. ``p`` ist eine Zeile/Mapping mit id, name, package_size und optional
    artikelnummer, category, source, einkaufspreis."""
    def feld(name):
        try:
            return p[name]
        except (KeyError, IndexError):
            return None
    liefer, nummern = bezug.get(feld("id"), ([], []))
    eigene = feld("artikelnummer")
    alle_nummern = ([eigene] if eigene else []) + [n for n in nummern if n != eigene]
    packung = (feld("package_size") or "").strip()
    teile_info = []
    if alle_nummern:
        teile_info.append("Art.-Nr. " + ", ".join(alle_nummern[:3]))
    if packung:
        teile_info.append(packung)
    if liefer:
        teile_info.append("Lieferant: " + ", ".join(liefer[:3]))
    preis = feld("einkaufspreis")
    if mit_preis and preis is not None and geld:
        teile_info.append(geld(preis) + " netto")
    elif mit_preis and ohne_preis_hinweis and preis is None:
        teile_info.append("kein Einkaufspreis hinterlegt")
    suche = " ".join(x for x in [feld("category"), feld("source"), packung] + liefer + alle_nummern if x)
    text = esc(feld("name")) + (f" · {esc(packung)}" if packung else "")
    return (f'<option value="{esc(wert if wert is not None else feld("id"))}"{" selected" if gewaehlt else ""}'
            f' data-suche="{esc(suche)}" data-info="{esc(" · ".join(teile_info))}" data-nummer="{esc("|".join(alle_nummern))}">{text}</option>')


def artikel_optionen(con, uid, produkte, mit_preis=False, gewaehlt=None, geld=None, ohne_preis_hinweis=False):
    bezug = bezugsinfo(con, uid)
    return "".join(artikel_option(p, bezug, mit_preis, gewaehlt=(gewaehlt is not None and str(p["id"]) == str(gewaehlt)), geld=geld,
                                  ohne_preis_hinweis=ohne_preis_hinweis) for p in produkte)


# ------------------------------------------------------------------ Suchregeln (Quelle der Wahrheit für Python)
# Dieselben Regeln stecken in static/suche.js – Änderungen immer an beiden Stellen (und in tests: werkzeuge/suchtest_regeln.py).

def falten(text):
    """'Weizenmehl Typ 550, 2,5 KG' -> 'weizenmehl typ 550 25 kg'"""
    t = (text or "").strip().lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"),
                     ("é", "e"), ("è", "e"), ("á", "a"), ("à", "a"), ("ç", "c"), ("ñ", "n")):
        t = t.replace(alt, neu)
    t = re.sub(r"(\d)[.,](\d)", r"\1\2", t)          # 2,5 kg und 2.5 kg sind dasselbe
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def ziel(text):
    """Bereitet einen Text einmal auf, damit die Suche ihn schnell pruefen kann."""
    worte = falten(text).split()
    return {
        "worte": worte,
        "kompakt": "".join(worte),
        "initialen": "".join(w[:1] for w in worte),
    }


def abstand(a, b, maximum):
    """Levenshtein-Abstand, bricht ab sobald er groesser als das Maximum ist."""
    if abs(len(a) - len(b)) > maximum:
        return maximum + 1
    if a == b:
        return 0
    vorher = list(range(len(b) + 1))
    for i, zeichen_a in enumerate(a, start=1):
        aktuell = [i]
        bester = i
        for j, zeichen_b in enumerate(b, start=1):
            kosten = 0 if zeichen_a == zeichen_b else 1
            wert = min(vorher[j] + 1, aktuell[j - 1] + 1, vorher[j - 1] + kosten)
            aktuell.append(wert)
            bester = min(bester, wert)
        if bester > maximum:
            return maximum + 1
        vorher = aktuell
    return vorher[-1]


def token_passt(ziel, token):
    """Ein einzelner Suchbegriff: Teilstueck, Wortanfang, Initialen oder Tippfehler."""
    if not token:
        return True
    if token in ziel["kompakt"]:
        return True
    if len(token) >= 2 and token in ziel["initialen"]:
        return True
    if len(token) < 3 or any(z.isdigit() for z in token):
        return False
    # zwei Tippfehler erst bei langen Woertern ("straciatela"),
    # bei kurzen fuehrt das sonst zu Unsinn ("frische" -> "Flasche")
    maximum = 2 if len(token) >= 9 else 1
    for wort in ziel["worte"]:
        if len(wort) < 3:
            continue
        if abstand(wort, token, maximum) <= maximum:
            return True
        if len(wort) > len(token) and abstand(wort[:len(token) + maximum], token, maximum) <= maximum:
            return True
    # Tippfehler in einem zusammengeschriebenen Suchbegriff
    # ("weizemehlsonnengold" fuer "Weizenmehl Sonnengold").
    # Erst ab 6 Zeichen und nur gleich lange Stuecke – sonst findet
    # "mehl" auch "Karamellsosse" und "kirsche" jedes "Daenische".
    if len(token) >= 6:
        kompakt = ziel["kompakt"]
        anfang = (token[0], token[1])
        laenge = len(token)
        for i, zeichen in enumerate(kompakt):
            if zeichen not in anfang or i + laenge > len(kompakt):
                continue
            # hier nur ein Tippfehler erlaubt: mit zwei wuerde "kirsche"
            # auch "Tuerkische" und "frische" auch "Flasche" finden
            if abstand(kompakt[i:i + laenge], token, 1) <= 1:
                return True
    return False


def passt(text_oder_ziel, anfrage):
    """True, wenn jeder Suchbegriff irgendwie in dem Text steckt."""
    tokens = falten(anfrage).split()
    if not tokens:
        return True
    z = text_oder_ziel if isinstance(text_oder_ziel, dict) else ziel(text_oder_ziel)
    return all(token_passt(z, t) for t in tokens)




def filtern(eintraege, anfrage, text_von):
    """Filtert eine Liste. text_von(eintrag) liefert den durchsuchbaren Text."""
    if not (anfrage or "").strip():
        return list(eintraege)
    tokens = falten(anfrage).split()
    if not tokens:
        return list(eintraege)
    treffer = []
    for eintrag in eintraege:
        z = ziel(text_von(eintrag))
        if all(token_passt(z, t) for t in tokens):
            treffer.append(eintrag)
    return treffer


def rang(name, extra="", nummer="", anfrage=""):
    """Relevanz (kleiner = besser, -1 = kein Treffer): 0 Name exakt · 1 Artikelnummer exakt · 2 Wortanfang im Namen ·
    3 mitten im Namen · 4 nur in weiteren Feldern · 5 ähnlich (Tippfehler/Initialen). Spiegel von ``opSuche.bewerten``."""
    tokens = falten(anfrage).split()
    if not tokens:
        return 3
    zn, ze, alle = ziel(name), ziel(extra or ""), ziel(f"{name or ''} {extra or ''}")
    voll = "".join(tokens)
    if zn["kompakt"] == voll:
        return 0
    for n in str(nummer or "").split("|"):
        if n and falten(n).replace(" ", "") == voll:
            return 1
    stufe = 2
    for t in tokens:
        if any(w.startswith(t) for w in zn["worte"]):
            k = 2
        elif t in zn["kompakt"]:
            k = 3
        elif t in ze["kompakt"] or t in (zn["kompakt"] + ze["kompakt"]):
            k = 4
        elif token_passt(alle, t):
            k = 5
        else:
            return -1
        stufe = max(stufe, k)
    return stufe


def rangliste(eintraege, anfrage, text_von):
    """Sortiert nach Relevanz (dann alphabetisch nach Name). ``text_von(e)`` -> (name, extra, nummer). Ähnliche Treffer (5) nur, wenn es
    weniger als 5 echte gibt. Nicht passende fallen heraus."""
    erg = []
    for e in eintraege:
        name, extra, nummer = text_von(e)
        r = rang(name, extra, nummer, anfrage)
        if r >= 0:
            erg.append((r, falten(name), e))
    if sum(1 for x in erg if x[0] < 5) >= 5:
        erg = [x for x in erg if x[0] < 5]
    erg.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in erg]
