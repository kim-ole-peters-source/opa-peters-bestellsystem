#!/usr/bin/env python3
"""AP11 – Arbeitszeitkonto, monatliche Lohnvorbereitung, Export für den Steuerberater, Aufgabenstatistik, Kennzahlen.

Wichtig (Auftrag AP11 §15): Die Lohnvorbereitung ist eine VORBEREITUNG, keine Lohnabrechnung. Es werden keine Lohnsteuer, keine
Sozialversicherungsbeiträge, kein Nettolohn und keine Zuschläge (Sonn-/Feiertag, Nacht) berechnet. Alle Annahmen stehen in
``docs/AP11_BERECHNUNGSANNAHMEN.md``.

Beträge (Stundenlohn, Festgehalt) werden nur berechnet, wenn der Aufrufer das Recht ``loehne.sehen`` hat (Parameter ``mit_verguetung``);
ohne dieses Recht werden die verschlüsselten Werte gar nicht erst entschlüsselt.
"""
import csv
import hashlib
import io
import json
import os
import re
import zipfile
from datetime import date, datetime, timedelta

import personal as per
import zeiterfassung as zt
from datenbank import transaktion

Fehler = per.Fehler
EXPORT_ORDNER = "personal_export"


# ---------------------------------------------------------------- Hilfen

def monat_pruefen(monat):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", str(monat or "")):
        raise Fehler("Bitte einen Monat im Format JJJJ-MM angeben.")
    return str(monat)


def monat_bereich(monat):
    j, m = int(monat[:4]), int(monat[5:7])
    erster = date(j, m, 1)
    letzter = (date(j + (m == 12), (m % 12) + 1, 1)) - timedelta(days=1)
    return erster, letzter


def monate_von_bis(von, bis):
    j, m = int(von[:4]), int(von[5:7])
    erg = []
    while f"{j:04d}-{m:02d}" <= bis:
        erg.append(f"{j:04d}-{m:02d}")
        m += 1
        if m == 13:
            j, m = j + 1, 1
    return erg


def vormonat(monat):
    j, m = int(monat[:4]), int(monat[5:7])
    return f"{j - (m == 1):04d}-{(m - 2) % 12 + 1:02d}"


def _stamm_von(mid):
    con = per.con_()
    try:
        s = con.execute("SELECT * FROM pers_stamm WHERE mitarbeiter_id=?", (mid,)).fetchone()
        return dict(s) if s else None
    finally:
        con.close()


def _tage_im_monat(von, bis, erster, letzter):
    """Tage eines Zeitraums, beschnitten auf den Monat."""
    v, b = max(per.tag(von), erster), min(per.tag(bis), letzter)
    d = v
    while d <= b:
        yield d
        d += timedelta(days=1)


def _abw_minuten_je_tag(a, stamm):
    if a["stunden_pro_tag_min"]:
        return int(a["stunden_pro_tag_min"])
    return per.tages_soll_min(stamm)


def _abw_im_monat(mid, stamm, monat, status=("genehmigt",)):
    """-> {art: {"tage": n, "min": m, "tage_liste": [(datum, min)], "unklar": bool}} nur aus den vereinbarten Arbeitstagen."""
    erster, letzter = monat_bereich(monat)
    erg = {}
    arbeitstage = {int(t) for t in str((stamm or {}).get("arbeitstage") or "").split(",") if t}
    for a in per.abwesenheiten(mid, erster, letzter, status=list(status)):
        e = erg.setdefault(a["art"], {"tage": 0.0, "min": 0, "tage_liste": [], "unklar": False})
        tage_gesamt = per._abw_tage(a, stamm)
        minuten = _abw_minuten_je_tag(a, stamm)
        if a["tage_manuell"] is not None:
            # von Hand bestätigte Tage: auf den Monat anteilig nach Kalendertagen verteilen wäre eine Annahme → stattdessen nur ganz im Monat
            if a["von"][:7] == monat and a["bis"][:7] == monat:
                e["tage"] += float(a["tage_manuell"])
                if minuten:
                    e["min"] += int(round(float(a["tage_manuell"]) * minuten))
                else:
                    e["unklar"] = True
            else:
                e["unklar"] = True       # Monatsüberschreitung bei von Hand bestätigten Tagen → nicht automatisch aufteilen
            continue
        if tage_gesamt is None or not arbeitstage:
            e["unklar"] = True
            continue
        for d in _tage_im_monat(a["von"], a["bis"], erster, letzter):
            if d.isoweekday() in arbeitstage:
                e["tage"] += 1
                if minuten:
                    e["min"] += minuten
                    e["tage_liste"].append((d.isoformat(), minuten))
                else:
                    e["unklar"] = True
    return erg


# ---------------------------------------------------------------- Arbeitszeitkonto

KONTO_ARTEN = [("soll_minderung", "Sollstunden mindern (z. B. Feiertag, Arbeitsausfall durch den Betrieb)"),
               ("gutschrift", "Stunden gutschreiben"), ("abzug", "Stunden abziehen (berechtigte Minusstunden)")]


def _soll_tage(stamm, erster, letzter, arbeitstage, tages):
    """Liste der Sollstunden je Tag (Datum, Minuten) eines Monats aus Eintritt, Austritt und vereinbarten Arbeitstagen."""
    start = erster
    if stamm.get("eintritt"):
        start = max(start, per.tag(stamm["eintritt"]))
    ende = letzter
    if stamm.get("austritt"):
        ende = min(ende, per.tag(stamm["austritt"]))
    d, erg = start, []
    while d <= ende:
        if d.isoweekday() in arbeitstage:
            erg.append((d, tages))
        d += timedelta(days=1)
    return erg


def _konto_live(mid, stamm, monat, heute=None):
    """Berechnung eines Monats aus den vorhandenen Daten (ohne Übertrag).

    Unterscheidet ausdrücklich (Auftrag AP11-Nachbesserung):
    soll_monat (vertraglich, ganzer Monat) · soll_bis_heute (bis gestern angefallen) · ist_bestaetigt · ist_unbestaetigt ·
    angerechnet (nur bis heute) · abwesenheit_geplant (zukünftig, zählt nicht) · saldo_vorlaeufig · saldo_bestaetigt.
    Ein bestätigter Saldo existiert erst, wenn der Monat zu Ende ist, alle Zeiten freigegeben und alle Sachverhalte geklärt sind."""
    heute = heute or per.heute()
    erster, letzter = monat_bereich(monat)
    zu_ende = heute > letzter
    # „bis heute angefallen“ = bis einschließlich gestern (der heutige Tag läuft noch)
    grenze = letzter if zu_ende else min(letzter, heute - timedelta(days=1))
    hinweise, unklar = [], []
    arbeitstage = {int(t) for t in str(stamm.get("arbeitstage") or "").split(",") if t}
    tages = per.tages_soll_min(stamm)
    soll_monat = soll_heute = None
    soll_tage = []
    if tages is None:
        hinweise.append("Sollstunden nicht berechenbar: Wochenstunden und Arbeitstage sind nicht beide hinterlegt. Es werden keine Minusstunden angenommen.")
        unklar.append("Sollstunden nicht berechenbar")
    else:
        soll_tage = _soll_tage(stamm, erster, letzter, arbeitstage, tages)
        soll_monat = sum(m for _d, m in soll_tage)
        soll_heute = sum(m for d, m in soll_tage if d <= grenze)
    abw = _abw_im_monat(mid, stamm, monat)
    angerechnet = geplant = 0
    for art in ("urlaub", "krank"):
        if art in abw:
            bis_heute = sum(m for d, m in abw[art]["tage_liste"] if per.tag(d) <= grenze)
            gesamt = abw[art]["min"]
            if zu_ende:
                bis_heute = gesamt
            angerechnet += bis_heute
            geplant += gesamt - bis_heute
            if abw[art]["unklar"]:
                hinweise.append(f"{dict(per.ABWESENHEITSARTEN)[art]}: Stunden nicht eindeutig ableitbar – bitte prüfen.")
                unklar.append(f"{dict(per.ABWESENHEITSARTEN)[art]} nicht eindeutig")
    unbezahlt_heute = unbezahlt_monat = 0
    if "unbezahlt" in abw:
        if abw["unbezahlt"]["unklar"] or soll_monat is None:
            hinweise.append("Unbezahlte Abwesenheit: Wirkung auf die Sollstunden nicht eindeutig – bitte prüfen.")
            unklar.append("Unbezahlte Abwesenheit nicht eindeutig")
        else:
            unbezahlt_monat = sum(m for _d, m in abw["unbezahlt"]["tage_liste"])
            unbezahlt_heute = sum(m for d, m in abw["unbezahlt"]["tage_liste"] if per.tag(d) <= grenze)
            soll_monat -= unbezahlt_monat
            soll_heute -= unbezahlt_heute
    abbau = abw.get("ueberstunden", {}).get("min", 0)
    if abw.get("ueberstunden", {}).get("unklar"):
        hinweise.append("Überstundenabbau: Stunden nicht eindeutig ableitbar – bitte prüfen.")
        unklar.append("Überstundenabbau nicht eindeutig")
    con = per.con_()
    try:
        buch = {"soll_minderung": 0, "gutschrift": 0, "abzug": 0}
        for r in con.execute("SELECT art, SUM(minuten) m FROM pers_konto_buchung WHERE mitarbeiter_id=? AND monat=? AND unternehmen_id=? GROUP BY art", (mid, monat, per.U())):
            buch[r["art"]] = int(r["m"] or 0)
    finally:
        con.close()
    eintraege = zt.eintraege_monat(monat, mid=mid)
    ist_best = sum(int(z["netto_min"] or 0) for z in eintraege if z["freigabe"] == "bestaetigt" and z["ende_utc"])
    ist_unbest = sum(int(z["netto_min"] or 0) for z in eintraege if z["freigabe"] == "offen" and z["ende_utc"])
    offen = sum(1 for z in eintraege if z["freigabe"] == "offen")
    unvollst = sum(1 for z in eintraege if not z["ende_utc"] or z["schicht_status"] == "laufend")
    beantragt = len(per.abwesenheiten(mid, erster, letzter, status=["beantragt"]))
    # Soll-Tage bis heute ohne jeden Zeiteintrag und ohne Abwesenheit: Ursache muss geklärt werden (fehlende Einteilung? Betriebsausfall?)
    belegt = {z["work_date"][:10] for z in eintraege}
    abw_tage = set()
    for art in ("urlaub", "krank", "unbezahlt", "ueberstunden"):
        abw_tage |= {d for d, _m in abw.get(art, {}).get("tage_liste", [])}
    ohne_zeit = sorted(d.isoformat() for d, _m in soll_tage if d <= grenze and d.isoformat() not in belegt and d.isoformat() not in abw_tage)
    soll_monat_w = None if soll_monat is None else max(0, soll_monat - buch["soll_minderung"])
    soll_heute_w = None if soll_heute is None else max(0, soll_heute - buch["soll_minderung"])
    zus = angerechnet + buch["gutschrift"] - buch["abzug"]
    saldo_vorl = None if soll_heute_w is None else ist_best + ist_unbest + zus - soll_heute_w
    saldo_best = None
    if zu_ende and soll_monat_w is not None and not offen and not unvollst and not beantragt and not unklar:
        saldo_best = ist_best + zus - soll_monat_w
    gruende = []
    if not zu_ende:
        gruende.append("Der Monat ist noch nicht zu Ende.")
    if offen:
        gruende.append(f"{offen} Arbeitszeit(en) noch nicht freigegeben.")
    if unvollst:
        gruende.append(f"{unvollst} Arbeitszeit(en) unvollständig (Arbeitsende fehlt).")
    if beantragt:
        gruende.append(f"{beantragt} Abwesenheit(en) noch nicht entschieden.")
    gruende += [u + "." for u in unklar]
    if gruende:
        hinweise.append("Saldo vorläufig – nicht festschreibbar: " + " ".join(gruende))
    if geplant:
        hinweise.append(f"Geplante zukünftige Abwesenheit ({per.stunden_text(geplant)}) ist noch nicht angerechnet und mindert keinen Saldo.")
    basis = saldo_best if saldo_best is not None else saldo_vorl
    if basis is not None and basis < 0:
        hinweise.append("Minusstunden: Bitte prüfen, ob sie berechtigt sind (kein Arbeitsausfall durch den Betrieb, Arbeitseinteilung vorhanden, Sachverhalt geklärt). Eine rechnerische Differenz ist noch kein verbindlicher Minussaldo; gegebenenfalls Sollstunden mindern.")
    if ohne_zeit and basis is not None and basis < 0:
        hinweise.append(f"{len(ohne_zeit)} Soll-Arbeitstag(e) ohne Zeiteintrag und ohne Abwesenheit – Ursache klären (fehlende Einteilung, Betriebsausfall, vergessene Buchung).")
    return {"soll": soll_monat, "soll_monat": soll_monat, "soll_bis_heute": soll_heute, "soll_wirksam": soll_monat_w, "soll_bis_heute_wirksam": soll_heute_w,
            "ist": ist_best, "ist_bestaetigt": ist_best, "ist_unbestaetigt": ist_unbest, "angerechnet": angerechnet, "abwesenheit_geplant": geplant, "abbau": abbau,
            "gutschrift": buch["gutschrift"], "abzug": buch["abzug"], "soll_minderung": buch["soll_minderung"],
            "saldo": saldo_vorl, "saldo_vorlaeufig": saldo_vorl, "saldo_bestaetigt": saldo_best,
            "vorlaeufig": saldo_best is None, "vorlaeufig_gruende": gruende, "monat_zu_ende": zu_ende,
            "hinweise": hinweise, "offen": offen, "unvollstaendig": unvollst, "beantragt": beantragt, "unklar": unklar, "tage_ohne_zeit": ohne_zeit,
            "minus_pruefen": bool(basis is not None and basis < 0)}


def konto(mid, monat, heute=None):
    """Arbeitszeitkonto der Person für einen Monat. Übertrag nur aus festgeschriebenen Monaten sicher; sonst als vorläufig gekennzeichnet."""
    monat = monat_pruefen(monat)
    stamm = _stamm_von(mid)
    if not stamm or not stamm.get("azk_aktiv"):
        return {"aktiv": False, "hinweise": ["Arbeitszeitkonto ist nicht aktiviert: Es wird nur die tatsächliche Arbeitszeit erfasst, ohne Sollstunden und ohne Minusstunden."]}
    start = (stamm.get("azk_start") or "")[:7]
    if not start:
        return {"aktiv": True, "start_fehlt": True, "hinweise": ["Für das Arbeitszeitkonto ist kein Startmonat hinterlegt."]}
    if monat < start:
        return {"aktiv": True, "vor_start": True, "start": start, "hinweise": [f"Das Arbeitszeitkonto beginnt erst im Monat {start}."]}
    con = per.con_()
    try:
        fest = {r["monat"]: dict(r) for r in con.execute("SELECT * FROM pers_konto_monat WHERE mitarbeiter_id=?", (mid,))}
    finally:
        con.close()
    kum = int(stamm.get("azk_anfangssaldo_min") or 0)
    kette = [{"monat": "Anfangssaldo", "saldo": kum, "fest": True}] if kum else []
    uebertrag_sicher = True
    for m in monate_von_bis(start, monat):
        if m < monat and m in fest:
            kum = fest[m]["kumuliert_min"]
            kette.append({"monat": m, "saldo": fest[m]["saldo_min"], "fest": True})
            continue
        live = _konto_live(mid, stamm, m, heute)
        if m < monat:
            uebertrag_sicher = False          # ein nicht festgeschriebener Vormonat macht den Übertrag vorläufig
            if live["saldo_bestaetigt"] is not None:
                kum += live["saldo_bestaetigt"]
                kette.append({"monat": m, "saldo": live["saldo_bestaetigt"], "fest": False})
            elif live["saldo_vorlaeufig"] is not None:
                kum += live["saldo_vorlaeufig"]
                kette.append({"monat": m, "saldo": live["saldo_vorlaeufig"], "fest": False, "vorlaeufig": True})
            else:
                kette.append({"monat": m, "saldo": None, "fest": False})
            continue
        uebertrag = kum
        erg = dict(live)
        sv, sb = live["saldo_vorlaeufig"], live["saldo_bestaetigt"]
        erg.update({"aktiv": True, "monat": m, "uebertrag": uebertrag, "uebertrag_sicher": uebertrag_sicher, "uebertrag_kette": kette,
                    "plus": max(0, sv) if sv is not None else None, "minus": max(0, -sv) if sv is not None else None,
                    "kumuliert": None if sv is None else uebertrag + sv,
                    "kumuliert_bestaetigt": uebertrag + sb if (sb is not None and uebertrag_sicher) else None, "fest": fest.get(m)})
        if not uebertrag_sicher:
            erg["hinweise"] = erg["hinweise"] + ["Der Übertrag stammt aus einem Vormonat, der noch nicht festgeschrieben ist – kumulierter Saldo vorläufig."]
        vormonat_fest = vormonat(m) in fest or m == start
        erg["vormonat_offen"] = not vormonat_fest
        if erg["fest"] and sb is not None and sb != erg["fest"]["saldo_min"]:
            erg["abweichung"] = sb - erg["fest"]["saldo_min"]
            erg["hinweise"] = erg["hinweise"] + [f"Seit dem Festschreiben hat sich der Saldo um {per.stunden_text(erg['abweichung'], True)} geändert (nachträgliche Änderung von Zeiten oder Abwesenheiten). Der festgeschriebene Stand bleibt unverändert; bitte per Buchung im aktuellen Monat ausgleichen."]
        return erg
    return {"aktiv": True, "hinweise": ["Keine Berechnung möglich."]}


def konto_buchen(mid, monat, art, minuten, grund, benutzer):
    monat = monat_pruefen(monat)
    if art not in dict(KONTO_ARTEN):
        raise Fehler("Unbekannte Buchungsart.")
    minuten = int(minuten)
    if minuten <= 0 or minuten > 24 * 60 * 31:
        raise Fehler("Bitte eine Dauer größer als 0 angeben.")
    if not str(grund or "").strip():
        raise Fehler("Bitte die Buchung begründen.")
    stamm = _stamm_von(mid)
    if not stamm or not stamm.get("azk_aktiv"):
        raise Fehler("Die Person hat kein aktives Arbeitszeitkonto.")
    con = per.con_()
    try:
        with transaktion(con):
            if con.execute("SELECT 1 FROM pers_konto_monat WHERE mitarbeiter_id=? AND monat=?", (mid, monat)).fetchone():
                raise Fehler("Dieser Monat ist festgeschrieben. Bitte im aktuellen Monat buchen.")
            con.execute("INSERT INTO pers_konto_buchung (unternehmen_id, mitarbeiter_id, monat, art, minuten, grund, benutzer, zeit) VALUES (?,?,?,?,?,?,?,?)",
                        (per.U(), mid, monat, art, minuten, str(grund)[:300], str(benutzer), per.jetzt_text()))
            per._log(con, benutzer, mid, "konto_buchung", nachher=f"{dict(KONTO_ARTEN)[art]} {per.stunden_text(minuten)} für {monat}", grund=grund)
    finally:
        con.close()


def konto_buchungen(mid, monat=""):
    con = per.con_()
    try:
        sql, par = "SELECT * FROM pers_konto_buchung WHERE mitarbeiter_id=? AND unternehmen_id=?", [mid, per.U()]
        if monat:
            sql += " AND monat=?"
            par.append(monat)
        return [dict(r) for r in con.execute(sql + " ORDER BY id", par)]
    finally:
        con.close()


def konto_festschreiben(mid, monat, benutzer, minus_geprueft=False, grund=""):
    """Schreibt einen Monat fest. Nur nach Monatsende, bei vollständiger Freigabe und geklärten Sachverhalten.
    Ein negativer Saldo wird nie allein aus der Rechendifferenz übernommen: er braucht eine ausdrückliche Prüfung mit Begründung."""
    k = konto(mid, monat)
    if not k.get("aktiv") or "saldo" not in k:
        raise Fehler("Für diesen Monat gibt es kein Arbeitszeitkonto.")
    if k.get("fest"):
        raise Fehler("Dieser Monat ist schon festgeschrieben.")
    if not k["monat_zu_ende"]:
        raise Fehler("Der Monat ist noch nicht zu Ende und kann nicht festgeschrieben werden.")
    if k["soll_wirksam"] is None:
        raise Fehler("Der Saldo ist nicht berechenbar (Wochenstunden oder Arbeitstage fehlen). Bitte zuerst die Arbeitszeitvereinbarung ergänzen.")
    if k["offen"]:
        raise Fehler(f"Es sind noch {k['offen']} Arbeitszeit(en) des Monats nicht freigegeben.")
    if k["unvollstaendig"]:
        raise Fehler(f"Es sind noch {k['unvollstaendig']} Arbeitszeit(en) ohne Arbeitsende.")
    if k["beantragt"]:
        raise Fehler(f"Es sind noch {k['beantragt']} Abwesenheit(en) nicht entschieden.")
    if k["unklar"]:
        raise Fehler("Es gibt ungeklärte Berechnungspunkte: " + "; ".join(k["unklar"]) + ".")
    if k.get("vormonat_offen"):
        raise Fehler("Der Vormonat ist noch nicht festgeschrieben. Bitte zuerst den Vormonat festschreiben.")
    saldo = k["saldo_bestaetigt"]
    if saldo is None:
        raise Fehler("Der Saldo ist noch nicht bestätigt: " + " ".join(k["vorlaeufig_gruende"]))
    if saldo < 0 and not (minus_geprueft and str(grund or "").strip()):
        raise Fehler("Der Monat hat eine negative Abweichung. Bitte ausdrücklich bestätigen, dass die Minusstunden geprüft wurden (Arbeitseinteilung, Betriebsausfall, Klärung), und eine Begründung angeben.")
    kumuliert = k["uebertrag"] + saldo
    con = per.con_()
    try:
        with transaktion(con):
            con.execute("INSERT INTO pers_konto_monat (mitarbeiter_id, monat, soll_min, ist_min, angerechnet_min, saldo_min, uebertrag_min, kumuliert_min, festgeschrieben_von, festgeschrieben_am) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (mid, monat, k["soll_wirksam"], k["ist"], k["angerechnet"] + k["gutschrift"] - k["abzug"], saldo, k["uebertrag"], kumuliert, str(benutzer), per.jetzt_text()))
            per._log(con, benutzer, mid, "konto_festgeschrieben", nachher=f"{monat}: Saldo {per.stunden_text(saldo, True)}", grund=(str(grund)[:300] if saldo < 0 else ""))
    finally:
        con.close()


# ---------------------------------------------------------------- Lohnvorbereitung

def _satz_text(v):
    if not v:
        return "nicht hinterlegt"
    if v["betrag"] is None:
        return "nicht lesbar"
    return per.euro(v["betrag"]) + (" je Stunde" if v["modell"] == "stunde" else " im Monat")


def _zeile(p, monat, mit_verguetung):
    mid = p["id"]
    stamm = p["stamm"] or {}
    erster, letzter = monat_bereich(monat)
    zu_ende = per.heute() > letzter
    grenze = letzter if zu_ende else min(letzter, per.heute() - timedelta(days=1))
    hinweise = []
    if not zu_ende:
        hinweise.append("Der Monat ist noch nicht beendet – alle Werte und Beträge sind vorläufig.")
    if not p["stamm"]:
        hinweise.append("Stammdaten fehlen.")
    elif not stamm.get("geprueft"):
        hinweise.append("Stammdaten sind aus dem Altbestand übernommen und noch nicht geprüft (Beschäftigungsart, Wochenstunden, Arbeitstage).")
    eintraege = zt.eintraege_monat(monat, mid=mid)
    bestaetigt = [z for z in eintraege if z["freigabe"] == "bestaetigt" and z["ende_utc"]]
    offen = [z for z in eintraege if z["freigabe"] == "offen"]
    unvollst = [z for z in eintraege if not z["ende_utc"] or z["schicht_status"] == "laufend"]
    minuten = sum(int(z["netto_min"] or 0) for z in bestaetigt)
    verlauf = per.verguetung_verlauf(mid) if mit_verguetung else []
    segmente, betrag_arbeit, betrag_abw = [], None, None
    festgehalt = None
    if mit_verguetung:
        gruppen = {}
        for z in bestaetigt:
            v = per.verguetung_am(mid, z["work_date"], verlauf)
            schl = (v["gueltig_ab"], v["modell"], v["betrag"]) if v else ("", "", None)
            g = gruppen.setdefault(schl, {"gueltig_ab": schl[0], "modell": schl[1], "satz": schl[2], "min": 0})
            g["min"] += int(z["netto_min"] or 0)
        for schl in sorted(gruppen):
            g = gruppen[schl]
            g["betrag"] = (g["min"] * g["satz"] + 30) // 60 if g["modell"] == "stunde" and g["satz"] else None
            segmente.append(g)
        if any(g["satz"] is None for g in segmente):
            hinweise.append("Für bestätigte Arbeitszeiten ist zum Tag keine Vergütung hinterlegt.")
        if any(g["modell"] == "monat" for g in segmente) and any(g["modell"] == "stunde" for g in segmente):
            hinweise.append("Im Monat wechselt das Vergütungsmodell (Stundenlohn ↔ Festgehalt) – bitte mit dem Steuerberater klären.")
        stunden_segmente = [g for g in segmente if g["modell"] == "stunde"]
        betrag_arbeit = sum(g["betrag"] or 0 for g in stunden_segmente) if stunden_segmente else None
        # Festgehalt: nur wenn im ganzen Monat genau ein Wert gilt
        gehaelter = {}
        for tag_ in (erster, letzter):
            v = per.verguetung_am(mid, tag_, verlauf)
            if v and v["modell"] == "monat":
                gehaelter[(v["gueltig_ab"], v["betrag"])] = v
        mitten = [v for v in verlauf if erster < per.tag(v["gueltig_ab"]) <= letzter]
        if gehaelter or any(v["modell"] == "monat" for v in mitten):
            if len(gehaelter) == 1 and not mitten:
                festgehalt = list(gehaelter.values())[0]["betrag"]
            else:
                hinweise.append("Das Festgehalt ändert sich im Monat. Eine anteilige Berechnung erfolgt nicht automatisch – bitte mit dem Steuerberater klären.")
            if stamm.get("eintritt") and erster < per.tag(stamm["eintritt"]) <= letzter or stamm.get("austritt") and erster <= per.tag(stamm["austritt"]) < letzter:
                hinweise.append("Eintritt oder Austritt im Monat: Ein anteiliges Festgehalt wird nicht automatisch berechnet.")
                festgehalt = None if festgehalt is not None else festgehalt
        if not verlauf:
            hinweise.append("Keine Vergütung hinterlegt.")
    abw = _abw_im_monat(mid, stamm, monat)
    abw_ergebnis = {}
    stundensatz_ok = True
    for art, e in abw.items():
        eintrag = {"tage": e["tage"], "min": e["min"], "unklar": e["unklar"], "betrag": None, "betrag_geplant": None, "tage_geplant": 0.0, "min_geplant": 0}
        if art in ("urlaub", "krank") and mit_verguetung and e["tage_liste"]:
            summe, hat_stunde, plan, hat_plan = 0, False, 0, False
            for d, m in e["tage_liste"]:
                v = per.verguetung_am(mid, d, verlauf)
                zukunft = per.tag(d) > grenze
                if zukunft:
                    eintrag["tage_geplant"] += 1
                    eintrag["min_geplant"] += m
                if v and v["modell"] == "stunde" and v["betrag"]:
                    wert = (m * v["betrag"] + 30) // 60
                    if zukunft:       # geplante zukünftige Abwesenheit ist keine entstandene Vergütung
                        plan += wert
                        hat_plan = True
                    else:
                        summe += wert
                        hat_stunde = True
            eintrag["betrag"] = summe if hat_stunde else None
            eintrag["betrag_geplant"] = plan if hat_plan else None
        elif art in ("urlaub", "krank") and e["tage_liste"]:
            for d, m in e["tage_liste"]:
                if per.tag(d) > grenze:
                    eintrag["tage_geplant"] += 1
                    eintrag["min_geplant"] += m
        if e["unklar"]:
            hinweise.append(f"{dict(per.ABWESENHEITSARTEN)[art]}: Tage oder Stunden sind nicht eindeutig ableitbar (Arbeitstage bzw. Stunden je Tag fehlen) – bitte prüfen.")
        abw_ergebnis[art] = eintrag
    if mit_verguetung:
        betrag_abw = sum(e["betrag"] or 0 for e in abw_ergebnis.values() if e["betrag"] is not None) if any(e["betrag"] is not None for e in abw_ergebnis.values()) else None
    beantragt = per.abwesenheiten(mid, erster, letzter, status=["beantragt"])
    if beantragt:
        hinweise.append(f"{len(beantragt)} Abwesenheit(en) noch nicht entschieden.")
    k = konto(mid, monat)
    if offen:
        hinweise.append(f"{len(offen)} Arbeitszeit(en) noch nicht freigegeben.")
    if unvollst:
        hinweise.append(f"{len(unvollst)} Arbeitszeit(en) unvollständig (Arbeitsende fehlt).")
    zeile = {"id": mid, "name": p["name"], "aktiv": p["aktiv"], "art": stamm.get("beschaeftigungsart", "unbestimmt"), "modell": stamm.get("verguetungsmodell", "offen"),
             "minuten": minuten, "eintraege": len(bestaetigt), "offen": len(offen), "unvollstaendig": len(unvollst), "abwesenheit": abw_ergebnis,
             "konto": k if k.get("aktiv") else None, "hinweise": hinweise, "beantragt": len(beantragt)}
    zeile["monat_zu_ende"] = zu_ende
    zeile["vollstaendig"] = zu_ende and not offen and not unvollst and not beantragt and not any(e["unklar"] for e in abw_ergebnis.values()) and not hinweise_blockierend(hinweise)
    if mit_verguetung:
        zeile.update({"segmente": segmente, "betrag_arbeit": betrag_arbeit, "betrag_abwesenheit": betrag_abw, "festgehalt": festgehalt,
                      "gueltiger_satz": _satz_text(per.verguetung_am(mid, letzter, verlauf)),
                      "betrag_abwesenheit_geplant": (sum(e["betrag_geplant"] or 0 for e in abw_ergebnis.values()) if any(e["betrag_geplant"] is not None for e in abw_ergebnis.values()) else None),
                      "betrag_gesamt": (None if betrag_arbeit is None and betrag_abw is None and festgehalt is None else (betrag_arbeit or 0) + (betrag_abw or 0) + (festgehalt or 0))})
    return zeile


def hinweise_blockierend(hinweise):
    return any(h.startswith(("Der Monat ist noch nicht beendet", "Stammdaten fehlen", "Keine Vergütung", "Im Monat wechselt", "Das Festgehalt ändert", "Eintritt oder Austritt", "Für bestätigte Arbeitszeiten")) for h in hinweise)


def vorbereitung(monat, mit_verguetung=False):
    """Monatsübersicht für den Steuerberater. ``mit_verguetung`` darf nur True sein, wenn der Aufrufer ``loehne.sehen`` hat."""
    monat = monat_pruefen(monat)
    erster, letzter = monat_bereich(monat)
    zeilen = []
    for p in per.personen_liste():
        stamm = p["stamm"] or {}
        if stamm.get("eintritt") and per.tag(stamm["eintritt"]) > letzter:
            continue
        if stamm.get("austritt") and per.tag(stamm["austritt"]) < erster:
            continue
        hat_daten = bool(zt.eintraege_monat(monat, mid=p["id"])) or bool(per.abwesenheiten(p["id"], erster, letzter, status=["beantragt", "genehmigt"]))
        if not p["aktiv"] and not hat_daten:
            continue
        zeilen.append(_zeile(p, monat, mit_verguetung))
    zeilen.sort(key=lambda z: z["name"].lower())
    vollstaendig = bool(zeilen) and all(z["vollstaendig"] for z in zeilen)
    offene = sum(z["offen"] for z in zeilen)
    d = {"monat": monat, "zeilen": zeilen, "vollstaendig": vollstaendig, "offene_freigaben": offene, "mit_verguetung": bool(mit_verguetung),
         "monat_zu_ende": per.heute() > letzter}
    d["hinweis"] = ("" if vollstaendig else "VORLÄUFIG – nicht vollständig: offene Freigaben, unvollständige Zeiten oder ungeklärte Punkte.")
    if not d["monat_zu_ende"]:
        d["hinweis"] = (d["hinweis"] + " Der Monat ist noch nicht zu Ende.").strip()
    d["inhalt_hash"] = inhalt_hash(d)
    return d


def inhalt_hash(d):
    kern = json.dumps({"v": d["mit_verguetung"], "z": d["zeilen"]}, sort_keys=True, ensure_ascii=False, default=str)
    return ("V1:" if d["mit_verguetung"] else "V0:") + hashlib.sha256(kern.encode()).hexdigest()


# ---------------------------------------------------------------- Export

def export_ordner():
    pfad = os.path.join(per.DATEN, EXPORT_ORDNER, f"u{per.U()}")
    os.makedirs(pfad, mode=0o700, exist_ok=True)
    return pfad


def _csv_bytes(kopf, zeilen):
    s = io.StringIO()
    w = csv.writer(s, delimiter=";", lineterminator="\r\n")
    w.writerow(kopf)
    w.writerows(zeilen)
    return ("﻿" + s.getvalue()).encode("utf-8")


def _ez(m):
    return "" if m is None else f"{m // 60}:{m % 60:02d}"


def _dez(m):
    return "" if m is None else f"{m / 60:.2f}".replace(".", ",")


def _cent(c):
    return "" if c is None else f"{c / 100:.2f}".replace(".", ",")


def _pdf_liste(titel, unterzeile, kopf, zeilen, breiten):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    puffer = io.BytesIO()
    doc = SimpleDocTemplate(puffer, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    stile = getSampleStyleSheet()
    klein = ParagraphStyle("k", parent=stile["BodyText"], fontSize=8.5, leading=10.5)
    fett = ParagraphStyle("f", parent=klein, fontName="Helvetica-Bold")
    from xml.sax.saxutils import escape
    daten = [[Paragraph(escape(str(k)), fett) for k in kopf]] + [[Paragraph(escape(str(z)), klein) for z in zeile] for zeile in zeilen]
    if not zeilen:
        daten.append([Paragraph("Keine Einträge – alles vollständig.", klein)] + [""] * (len(kopf) - 1))
    tabelle = Table(daten, colWidths=[b * mm for b in breiten], repeatRows=1)
    tabelle.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8E2D9")), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                                 ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    doc.build([Paragraph(escape(titel), stile["Title"]), Paragraph(escape(unterzeile), stile["Normal"]), Spacer(1, 5 * mm), tabelle])
    return puffer.getvalue()


def export_erstellen(monat, benutzer, mit_verguetung=False):
    """Erzeugt einen neuen, nachvollziehbaren Exportstand (ZIP). Ein vorläufiger Export ist möglich, wird aber als solcher gekennzeichnet."""
    monat = monat_pruefen(monat)
    d = vorbereitung(monat, mit_verguetung)
    if not d["zeilen"]:
        raise Fehler("Für diesen Monat gibt es keine Mitarbeiter oder Zeiten zum Exportieren.")
    vollst = d["vollstaendig"] and d["monat_zu_ende"]
    kennzeichen = "VOLLSTAENDIG" if vollst else "VORLAEUFIG"
    erstellt = datetime.now(per.TZ)
    con = per.con_()
    try:
        n = con.execute("SELECT COUNT(*) FROM pers_export_staende WHERE unternehmen_id=? AND monat=?", (per.U(), monat)).fetchone()[0] + 1
    finally:
        con.close()
    stand = f"Stand {n}"
    markierung = "" if vollst else "VORLÄUFIG – NICHT VOLLSTÄNDIG · "
    # --- Tabellen
    kopf = ["Mitarbeiter-ID", "Name", "Beschäftigungsart", "Vergütungsmodell", "Bestätigte Stunden (h:mm)", "Bestätigte Stunden (dezimal)", "Urlaubstage", "Urlaub (h:mm)", "Krankheitstage", "Krankheit (h:mm)",
            "Überstundenabbau (h:mm)", "Unbezahlte Tage", "Offene Freigaben", "Unvollständige Zeiten", "Unbestätigte Stunden (h:mm)", "Geplante Abwesenheit (h:mm, nicht angerechnet)",
            "Konto: Soll Monat (h:mm)", "Konto: Soll bis heute (h:mm)", "Konto: bestätigter Saldo (h:mm)", "Konto: vorläufige Abweichung (h:mm)", "Status", "Hinweise"]
    if mit_verguetung:
        kopf[4:4] = ["Gültiger Satz am Monatsende"]
        kopf += ["Bestätigte Arbeitsvergütung (EUR)", "Angefallene Abwesenheit (EUR, vorläufig)", "Geplante Abwesenheit (EUR, NICHT in der Summe)", "Festgehalt (EUR)", "Summe (EUR, vorläufig, ohne geplante Abwesenheit, keine Lohnabrechnung)"]
    zeilen = []
    for z in d["zeilen"]:
        a = z["abwesenheit"]
        k = z["konto"] or {}
        r = [z["id"], z["name"], dict(per.BESCHAEFTIGUNGSARTEN).get(z["art"], z["art"]), dict(per.VERGUETUNGSMODELLE).get(z["modell"], z["modell"]), _ez(z["minuten"]), _dez(z["minuten"]),
             f"{a.get('urlaub', {}).get('tage', 0):g}", _ez(a.get("urlaub", {}).get("min", 0)), f"{a.get('krank', {}).get('tage', 0):g}", _ez(a.get("krank", {}).get("min", 0)),
             _ez(a.get("ueberstunden", {}).get("min", 0)), f"{a.get('unbezahlt', {}).get('tage', 0):g}", z["offen"], z["unvollstaendig"],
             _ez(k.get("ist_unbestaetigt", 0)) if k else _ez(sum(int(e["netto_min"] or 0) for e in zt.eintraege_monat(monat, mid=z["id"]) if e["freigabe"] == "offen" and e["ende_utc"])),
             _ez(sum(e.get("min_geplant", 0) for e in a.values())),
             _ez(k.get("soll_wirksam")) if k else "", _ez(k.get("soll_bis_heute_wirksam")) if k else "",
             (per.stunden_text(k["saldo_bestaetigt"], True) if k.get("saldo_bestaetigt") is not None else "nicht bestätigt") if k else "",
             (per.stunden_text(k["saldo_vorlaeufig"], True) + " (vorläufig)" if k.get("saldo_bestaetigt") is None else "") if k and k.get("saldo_vorlaeufig") is not None else "",
             "vollständig" if z["vollstaendig"] else "VORLÄUFIG", " | ".join(z["hinweise"])]
        if mit_verguetung:
            r[4:4] = [z["gueltiger_satz"]]
            r += [_cent(z["betrag_arbeit"]), _cent(z["betrag_abwesenheit"]), _cent(z["betrag_abwesenheit_geplant"]), _cent(z["festgehalt"]), _cent(z["betrag_gesamt"])]
        zeilen.append(r)
    csv_haupt = _csv_bytes(kopf, zeilen)
    # Arbeitszeiten je Eintrag
    az_zeilen = []
    namen = {z["id"]: z["name"] for z in d["zeilen"]}
    for z in zt.eintraege_monat(monat):
        if z["mitarbeiter_id"] not in namen:
            continue
        az_zeilen.append([z["work_date"], namen[z["mitarbeiter_id"]], z["mitarbeiter_id"], z["work_location"], z["start_time"], z["end_time"] or "", z["pause_min"], _ez(z["netto_min"]),
                          {"bestaetigt": "bestätigt", "offen": "NICHT bestätigt"}.get(z["freigabe"], z["freigabe"]), z["freigabe_von"], z["note"] or ""])
    csv_az = _csv_bytes(["Datum", "Name", "Mitarbeiter-ID", "Standort", "Beginn", "Ende", "Pause (Min.)", "Netto (h:mm)", "Freigabe", "Freigegeben von", "Bemerkung"], az_zeilen)
    # Abwesenheiten (ohne Diagnose; Krankheit nur als „Krankheit“)
    erster, letzter = monat_bereich(monat)
    abw_zeilen = []
    for a in per.abwesenheiten("", erster, letzter, status=["genehmigt", "beantragt"]):
        if a["mitarbeiter_id"] in namen:
            abw_zeilen.append([namen[a["mitarbeiter_id"]], a["mitarbeiter_id"], dict(per.ABWESENHEITSARTEN)[a["art"]], a["von"], a["bis"], a["status"],
                               "" if a["tage_manuell"] is None else f"{a['tage_manuell']:g}", a["tage_grund"]])
    csv_abw = _csv_bytes(["Name", "Mitarbeiter-ID", "Art", "Von", "Bis", "Status", "Tage (von Hand bestätigt)", "Begründung"], abw_zeilen)
    # PDF
    pdf_kopf = ["Name", "Art / Modell", "Bestät. Std.", "Unbest. Std.", "Urlaub", "Krank", "Unbezahlt", "Offen", "Konto bestät.", "Konto vorl.", "Status / Hinweise"]
    pdf_breiten = [32, 32, 18, 18, 16, 16, 16, 12, 20, 24, 70]
    if mit_verguetung:
        pdf_kopf = ["Name", "Art / Satz", "Bestät. Std.", "Urlaub", "Krank", "Offen", "Betrag bestät.+angef.", "Geplant (nicht enth.)", "Status / Hinweise"]
        pdf_breiten = [32, 40, 18, 16, 16, 12, 28, 26, 70]
    pdf_zeilen = []
    for z in d["zeilen"]:
        a = z["abwesenheit"]
        k = z["konto"] or {}
        kb = (per.stunden_text(k["saldo_bestaetigt"], True) if k.get("saldo_bestaetigt") is not None else "nicht bestätigt") if k else "–"
        kv = (per.stunden_text(k["saldo_vorlaeufig"], True) if k.get("saldo_vorlaeufig") is not None and k.get("saldo_bestaetigt") is None else "") if k else ""
        unb = k.get("ist_unbestaetigt", 0) if k else sum(int(e["netto_min"] or 0) for e in zt.eintraege_monat(monat, mid=z["id"]) if e["freigabe"] == "offen" and e["ende_utc"])
        stat = ("vollständig" if z["vollstaendig"] else "VORLÄUFIG") + ". " + " ".join(z["hinweise"])
        if mit_verguetung:
            pdf_zeilen.append([z["name"], f"{dict(per.BESCHAEFTIGUNGSARTEN).get(z['art'], z['art'])}\n{z['gueltiger_satz']}", per.stunden_text(z["minuten"]), f"{a.get('urlaub', {}).get('tage', 0):g} Tg.",
                               f"{a.get('krank', {}).get('tage', 0):g} Tg.", z["offen"] + z["unvollstaendig"], per.euro(z["betrag_gesamt"]) + (" (vorl.)" if not z["vollstaendig"] else ""),
                               per.euro(z["betrag_abwesenheit_geplant"]), stat])
        else:
            pdf_zeilen.append([z["name"], f"{dict(per.BESCHAEFTIGUNGSARTEN).get(z['art'], z['art'])} / {dict(per.VERGUETUNGSMODELLE).get(z['modell'], z['modell'])}", per.stunden_text(z["minuten"]), per.stunden_text(unb),
                               f"{a.get('urlaub', {}).get('tage', 0):g} Tg.", f"{a.get('krank', {}).get('tage', 0):g} Tg.",
                               f"{a.get('unbezahlt', {}).get('tage', 0):g} Tg.", z["offen"] + z["unvollstaendig"], kb, kv, stat])
    pdf = _pdf_liste(f"{markierung}Lohnvorbereitung {monat} ({stand})",
                        f"Vorbereitung für den Steuerberater – KEINE Lohnabrechnung. Erstellt {erstellt.strftime('%d.%m.%Y %H:%M')} von {benutzer}."
                        + ("" if mit_verguetung else " Ohne Vergütungsangaben.") + ("" if vollst else " Dieser Stand ist unvollständig."),
                        pdf_kopf, pdf_zeilen, pdf_breiten)
    lies = (f"Personalexport {monat} – {stand} – {'VOLLSTÄNDIG (alle Zeiten freigegeben, Monat beendet)' if vollst else 'VORLÄUFIG – NICHT VOLLSTÄNDIG'}\n"
            f"Erstellt am {erstellt.strftime('%d.%m.%Y %H:%M')} von {benutzer}\n\n"
            "Das ist eine Vorbereitung für die Lohnabrechnung durch den Steuerberater, keine verbindliche Lohnabrechnung.\n"
            "Nicht berechnet werden: Lohnsteuer, Sozialversicherungsbeiträge, Nettolohn, Sonn-/Feiertags- und Nachtzuschläge.\n"
            + ("Vergütungsangaben sind enthalten: bestätigte Arbeitsvergütung (aus bestätigten Stunden und den zum Tag gültigen Sätzen), angefallene Abwesenheit bis gestern; geplante zukünftige Abwesenheit steht getrennt und ist NICHT in der Summe.\n" if mit_verguetung else "Vergütungsangaben sind NICHT enthalten (dem erstellenden Benutzer fehlt das Recht, Löhne zu sehen).\n")
            + "Krankheit wird nur als „Krankheit“ ausgewiesen, ohne medizinische Angaben.\n"
            "Annahmen und offene Rechtsfragen: siehe docs/AP11_BERECHNUNGSANNAHMEN.md im Projekt.\n"
            "Spätere Korrekturen erzeugen einen neuen Stand; frühere Stände bleiben unverändert erhalten.\n"
            "Es erfolgt keine automatische Übermittlung an den Steuerberater.\n")
    if not d["monat_zu_ende"]:
        lies += ("\nHINWEIS: Der Monat ist noch nicht zu Ende. Alle Werte, auch bestätigte, sind VORLÄUFIG. Kontosalden sind rechnerische Zwischenstände (Soll nur bis gestern) und keine "
                 "festgestellten Plus- oder Minusstunden; zukünftige Arbeitstage zählen nicht als Minusstunden.\n")
    lies += ("\nKontosalden: „bestätigter Saldo“ gibt es erst nach Monatsende, vollständiger Freigabe und Klärung aller Sachverhalte. Eine negative Abweichung ist erst nach ausdrücklicher Prüfung ein Minussaldo.\n")
    if d["hinweis"]:
        lies += "\n" + d["hinweis"] + "\n"
    teile = {f"01_Lohnvorbereitung_{monat}.csv": csv_haupt, f"01_Lohnvorbereitung_{monat}.pdf": pdf, f"02_Arbeitszeiten_{monat}.csv": csv_az,
             f"03_Abwesenheiten_{monat}.csv": csv_abw, "LIES_MICH.txt": lies.encode("utf-8")}
    summen = "".join(f"{hashlib.sha256(v).hexdigest()}  {k}\n" for k, v in sorted(teile.items()))
    teile["PRUEFSUMMEN.sha256"] = summen.encode()
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for k in sorted(teile):
            zf.writestr(zipfile.ZipInfo(k, date_time=erstellt.timetuple()[:6]), teile[k])
    daten = puffer.getvalue()
    name = f"Personalexport_{monat}_Stand{n}_{kennzeichen}.zip"
    pfad = os.path.join(export_ordner(), name)
    with open(os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(daten)
    con = per.con_()
    try:
        with transaktion(con):
            con.execute("INSERT INTO pers_export_staende (unternehmen_id, monat, erstellt_am, erstellt_von, dateiname, sha256, groesse, vollstaendig, hinweise, inhalt_hash) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (per.U(), monat, per.jetzt_text(), str(benutzer), name, hashlib.sha256(daten).hexdigest(), len(daten), 1 if vollst else 0, d["hinweis"][:300], d["inhalt_hash"]))
            per._log(con, benutzer, "", "personalexport", nachher=f"{monat} {stand} {kennzeichen}{' ohne Vergütung' if not mit_verguetung else ''}")
    finally:
        con.close()
    return name, daten, vollst


def exporte(monat=""):
    con = per.con_()
    try:
        sql, par = "SELECT * FROM pers_export_staende WHERE unternehmen_id=?", [per.U()]
        if monat:
            sql += " AND monat=?"
            par.append(monat)
        return [dict(r) for r in con.execute(sql + " ORDER BY id DESC", par)]
    finally:
        con.close()


def export_lesen(export_id):
    """-> (dateiname, bytes). Prüft Unternehmen und Prüfsumme gegen den gespeicherten Stand."""
    con = per.con_()
    try:
        r = con.execute("SELECT * FROM pers_export_staende WHERE id=? AND unternehmen_id=?", (int(export_id), per.U())).fetchone()
    finally:
        con.close()
    if not r:
        raise Fehler("Diesen Exportstand gibt es nicht.")
    pfad = os.path.join(export_ordner(), os.path.basename(r["dateiname"]))
    if not os.path.isfile(pfad):
        raise Fehler("Die Exportdatei fehlt auf dem Server.")
    with open(pfad, "rb") as f:
        daten = f.read()
    if hashlib.sha256(daten).hexdigest() != r["sha256"]:
        raise Fehler("Die Exportdatei stimmt nicht mehr mit dem gespeicherten Stand überein.")
    return r["dateiname"], daten


def stand_veraltet(monat, mit_verguetung):
    """True, wenn es für den Monat einen Export gibt, die aktuellen Daten sich aber seitdem geändert haben."""
    letzte = [e for e in exporte(monat) if e["inhalt_hash"].startswith("V1:" if mit_verguetung else "V0:")]
    if not letzte:
        return None
    return letzte[0]["inhalt_hash"] != vorbereitung(monat, mit_verguetung)["inhalt_hash"]


# ---------------------------------------------------------------- Aufgabenstatistik (keine Rangliste, keine Bewertung)

def _iso_datum(text):
    t = str(text or "")
    if re.match(r"\d{4}-\d{2}-\d{2}", t):
        return t[:10]
    m = re.match(r"(\d{2})\.(\d{2})\.(\d{4})", t)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""


def aufgabenstatistik(von, bis, standort=""):
    """Zählt nur tatsächlich gespeicherte Erledigungen (Tagesaufgaben aus dem Standort-Cockpit, Produktionsaufgaben).
    Reihenfolge: alphabetisch nach Name – ausdrücklich KEINE Rangliste."""
    v, b = per.tag(von).isoformat(), per.tag(bis).isoformat()
    namen = {p["id"]: p["name"] for p in H_mit().personen()}
    standortname = per.H.get("standort_name") or (lambda s: s)
    zeilen = {}

    def zeile(mid, fallback):
        schl = mid or ("name:" + (fallback or "").strip().lower()) if (mid or fallback) else "ohne"
        return zeilen.setdefault(schl, {"mid": mid or "", "name": namen.get(mid) or (fallback or "").strip() or "ohne Zuordnung (keine Person gespeichert)", "tages": 0, "produktion": 0, "standorte": {}})

    con = per.con_()
    try:
        for r in con.execute("SELECT location_id, completed_by, mitarbeiter_id, erledigt_iso, updated_at FROM cockpit_item_states WHERE unternehmen_id=? AND item_type='task' AND state='done'", (per.U(),)):
            tag_ = _iso_datum(r["erledigt_iso"]) or _iso_datum(r["updated_at"])
            if not tag_ or not (v <= tag_ <= b) or (standort and r["location_id"] != standort):
                continue
            z = zeile(r["mitarbeiter_id"], r["completed_by"])
            z["tages"] += 1
            z["standorte"][r["location_id"]] = z["standorte"].get(r["location_id"], 0) + 1
        for r in con.execute("SELECT erledigt_standort, erledigt_von, erledigt_von_id, erledigt_am FROM prod_aufgaben WHERE unternehmen_id=? AND status='fertig' AND erledigt_am IS NOT NULL", (per.U(),)):
            tag_ = _iso_datum(r["erledigt_am"])
            if not tag_ or not (v <= tag_ <= b) or (standort and r["erledigt_standort"] != standort):
                continue
            z = zeile(r["erledigt_von_id"], r["erledigt_von"])
            z["produktion"] += 1
            s = r["erledigt_standort"] or ""
            z["standorte"][s] = z["standorte"].get(s, 0) + 1
    finally:
        con.close()
    erg = sorted(zeilen.values(), key=lambda z: z["name"].lower())
    for z in erg:
        z["standorte"] = {(standortname(s) if s else "ohne Standort"): n for s, n in sorted(z["standorte"].items())}
    return {"von": v, "bis": b, "zeilen": erg, "tages": sum(z["tages"] for z in erg), "produktion": sum(z["produktion"] for z in erg)}


def H_mit():
    return per.H["mitarbeiter"]


# ---------------------------------------------------------------- Kennzahlen für das Admin-Dashboard

def dashboard_zahlen():
    heute = per.heute()
    jetzt = zt.jetzt_utc()
    gruppen = zt.offene_zeiten(bis_datum=heute, jetzt=jetzt)
    offen = enden = auffaellig = 0
    for liste in gruppen.values():
        for e in liste:
            offen += 1
            arten = {a[0] if isinstance(a, (list, tuple)) else a.get("art") for a in e["auffaellig"]}
            if "ende_fehlt" in arten:
                enden += 1
            elif e["auffaellig"]:
                auffaellig += 1
    bald = per.abwesenheiten("", heute, heute + timedelta(days=14), status=["genehmigt"])
    beantragt = per.abwesenheiten("", None, None, status=["beantragt"])
    vm = vormonat(f"{heute.year:04d}-{heute.month:02d}")
    try:
        lv = vorbereitung(vm, False)
        lv_offen = 0 if lv["vollstaendig"] or not lv["zeilen"] else sum(1 for z in lv["zeilen"] if not z["vollstaendig"])
    except Fehler:
        lv_offen = 0
        lv = {"monat": vm}
    return {"offene_freigaben": offen, "fehlende_enden": enden, "auffaellig": auffaellig, "abwesenheiten_bald": len(bald), "urlaub_offen": len(beantragt),
            "lohnvorbereitung_unvollstaendig": lv_offen, "lohnmonat": lv["monat"]}
