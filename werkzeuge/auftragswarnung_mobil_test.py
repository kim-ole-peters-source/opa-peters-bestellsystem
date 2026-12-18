#!/usr/bin/env python3
"""Gezielter Regressionstest mit fiktiven Daten; optional Playwright für mobile Geometrie."""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import kundenbestellungen as kb
import verwaltung_auftraege as va
import navigation as nav


def test_warnungen():
    def e(art, name, titel):
        return dict(art=art, name=name, titel=titel, seit="2026-12-17", ziel="/admin/auftrag?id=42")
    neu = e("neue_bestellung", "Neuer Kundenauftrag", "Normaler Testauftrag")
    ueber = e("uebergabe", "Shop-Bestellung nicht übergeben", "Fehlerauftrag <X>")
    rechnung = e("rechnung", "Rechnung erstellen", "Rechnungswunsch")
    assert va.auftragshinweise([]) == ""
    assert va.auftragshinweise([neu]) == ""
    html = va.auftragshinweise([neu, ueber, ueber, rechnung])
    assert "Normaler Testauftrag" not in html and "Offene Vorgänge" not in html
    assert "2 · Shop-Bestellung nicht übergeben" in html and "Fehlerauftrag &lt;X&gt;" in html
    assert 'kb-auftragswarnung kritisch' in html and 'Rechnungswunsch' in html
    assert 'href="/admin/auftrag?id=42"' in html
    with patch.object(va.au, 'aufgaben_offen', side_effect=RuntimeError("test")):
        assert "nicht geprüft" in va.auftragshinweise()
    assert "/admin/auftraege/vorlagen" not in va.auftragswerkzeuge()
    mail = e("mail_unklar", "E-Mail ohne sichere Zuordnung", "Alte Kundenmail")
    versand = e("mailversand", "Versandproblem", "Alte Ausgangsmail")
    assert va.auftragshinweise([neu, mail, versand]) == ""
    assert "Fehlerauftrag" in va.auftragshinweise([mail, versand, ueber])
    print("PASS: keine Sammelliste bei normalen Aufträgen; Fehler/Rechnungswünsche bleiben erreichbar")


if __name__ == "__main__":
    test_warnungen()
    if "--mobil" in sys.argv:
        print("Die aktuelle mobile Prüfung befindet sich in auftragsansicht_browser_test.py.")
        from auftragsansicht_browser_test import main
        main()
