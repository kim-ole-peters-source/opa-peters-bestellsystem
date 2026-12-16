#!/usr/bin/env python3
"""Einmaliges Umstellungswerkzeug „Manufaktur Premium“: ersetzt feste Farbwerte der alten Oberfläche durch die zentralen Design-Tokens.

Die Zuordnung richtet sich nach Farbton, Helligkeit und der CSS-Eigenschaft (Text, Fläche, Rahmen), nicht nach dem einzelnen Wert.
Aufruf:  python3 werkzeuge/farben_umstellen.py [--trocken] Datei …     (ohne --trocken wird die Datei überschrieben)
Nicht angefasst werden: öffentlicher Shop (onlineshop.css), PDF-Farben (colors.HexColor), das Logo (Farben der Marke).
"""
import colorsys
import re
import sys
from collections import Counter

ERSETZT = Counter()
OFFEN = Counter()


def hsl(h):
    r, g, b = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    return hh * 360, s * 100, l * 100


def art(vor):
    """-> 'text' | 'flaeche' | 'rahmen' nach der CSS-Eigenschaft unmittelbar vor dem Farbwert."""
    m = re.search(r"([a-zA-Z-]+)\s*:\s*[^;{}]*$", vor)
    p = (m.group(1) if m else "").lower()
    if p in ("color", "fill", "stroke", "accent-color", "caret-color", "text-decoration-color") or p.endswith("-color") and "background" not in p and "border" not in p and "outline" not in p:
        return "text"
    if "border" in p or "outline" in p:
        return "rahmen"
    if "background" in p:
        return "flaeche"
    if "shadow" in p:
        return "schatten"
    return "flaeche"


def abbilden(h, wie):
    h = h.upper()
    if h == "#FFFFFF":
        return "var(--op-surface)"
    hue, s, l = hsl(h)
    if s < 9 and l > 97:
        return "var(--op-surface)"
    # ---- Marken-Rot der alten Oberfläche -> Bordeaux
    if h in ("#C44D49", "#C65A4B", "#D8A69F", "#EF9C92", "#C0507A", "#7A4FB0", "#B4432F"):
        return {"text": "var(--op-primary)", "rahmen": "var(--op-primary)", "flaeche": "var(--op-primary)" if l < 60 else "var(--op-selected)"}.get(wie, "var(--op-primary)")
    # ---- Neutrale und warme Töne (Beige, Braun, Grau)
    warm = (s < 15 and not 140 < hue < 260) or (15 <= hue <= 50 and s < 75 and l > 20) or (l < 22 and 10 < hue < 50)
    if warm and not (30 <= hue <= 50 and s >= 60 and 60 <= l <= 90):
        if wie == "text":
            return "var(--op-text)" if l < 32 else ("var(--op-muted)" if l < 72 else "var(--op-border)")
        if wie == "rahmen":
            return "var(--op-border)" if l >= 62 else "var(--op-muted)"
        if wie == "flaeche":
            if l >= 91:
                return "var(--op-background)"
            if l >= 62:
                return "var(--op-border)"
            return "var(--op-primary)" if l < 32 else "var(--op-muted)"      # dunkle Füllungen waren Hauptaktionen/aktive Auswahl
    # ---- Zustandsfarben nach Farbton
    if hue >= 345 or hue < 22:           # Rot
        stufe = "bg" if l >= 91 else ("rand" if l >= 66 else "fg")
        return {"bg": "var(--st-fehler-bg)", "rand": "var(--st-fehler-rand)", "fg": "var(--st-fehler-fg)"}[stufe] if wie != "text" or stufe != "bg" else "var(--st-fehler-fg)"
    if 22 <= hue < 62:                    # Gelb, Bernstein, Honig
        stufe = "bg" if l >= 88 else ("rand" if l >= 55 else "fg")
        if wie == "text":
            return "var(--st-warn-fg)"
        return {"bg": "var(--st-warn-bg)", "rand": "var(--st-warn-rand)", "fg": "var(--st-warn-fg)"}[stufe]
    if 62 <= hue < 190:                   # Grün
        stufe = "bg" if l >= 88 else ("rand" if l >= 62 else "fg")
        if wie == "text":
            return "var(--st-ok-fg)"
        return {"bg": "var(--st-ok-bg)", "rand": "var(--st-ok-rand)", "fg": "var(--st-ok-fg)"}[stufe]
    if 190 <= hue < 270:                  # Blau
        stufe = "bg" if l >= 90 else ("rand" if l >= 62 else "fg")
        if wie == "text":
            return "var(--st-best-fg)"
        return {"bg": "var(--st-best-bg)", "rand": "var(--st-best-rand)", "fg": "var(--st-best-fg)"}[stufe]
    OFFEN[h] += 1
    return h


def verarbeite(text):
    def ersetze(m):
        h = m.group(0)
        wie = art(text[max(0, m.start() - 160):m.start()])
        neu = abbilden(h, wie if wie != "schatten" else "flaeche")
        if neu != h:
            ERSETZT[h.upper()] += 1
        return neu

    text = re.sub(r"(?<![\w&])#[0-9a-fA-F]{6}\b(?![\w-])", ersetze, text)

    def rgba(m):
        r, g, b, a = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        if max(r, g, b) < 90:
            return f"rgba(56, 38, 41, {a})"
        if min(r, g, b) > 230:
            return f"rgba(248, 245, 240, {a})"
        return m.group(0)
    return re.sub(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)", rgba, text)


def main():
    trocken = "--trocken" in sys.argv
    for pfad in [a for a in sys.argv[1:] if not a.startswith("--")]:
        alt = open(pfad, encoding="utf-8").read()
        neu = verarbeite(alt)
        if not trocken and neu != alt:
            open(pfad, "w", encoding="utf-8").write(neu)
    print("ersetzt:", sum(ERSETZT.values()), "· unverändert gelassen (kein Muster):", dict(OFFEN))


if __name__ == "__main__":
    main()
