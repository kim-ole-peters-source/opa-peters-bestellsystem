#!/usr/bin/env python3
"""Künstliche Rechnungsdateien für die AP09-Tests (PDF mit Text, PDF ohne Text, E-Rechnung XML, ZUGFeRD-ähnliche PDF).

Nur für Tests. Es sind erfundene Lieferanten und Zahlen. Benötigt ``reportlab`` (nur im Test, nicht im Programm).
"""
import io
import zlib

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SPALTEN = [40, 70, 140, 340, 380, 430, 490, 535]


def rechnung_pdf(lieferant, nummer, datum, zeilen, netto="", gutschrift=False, zusatz="", kopf_titel=None):
    """``zeilen``: (Pos, Artikelnr, Bezeichnung, Menge, Einheit, Einzelpreis, Rabatt %, Gesamt)."""
    puffer = io.BytesIO()
    c = canvas.Canvas(puffer, pagesize=A4, pageCompression=0)
    breite, hoehe = A4
    y = hoehe - 50
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, y, lieferant)
    y -= 16
    c.setFont("Helvetica", 9)
    c.drawString(40, y, "Musterstraße 1 · 12345 Beispielstadt")
    y -= 28
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, y, kopf_titel or ("Gutschrift" if gutschrift else "Rechnung"))
    y -= 20
    c.setFont("Helvetica", 9)
    c.drawString(40, y, f"Rechnungsnummer: {nummer}")
    y -= 12
    c.drawString(40, y, f"Rechnungsdatum: {datum}")
    if zusatz:
        y -= 12
        c.drawString(40, y, zusatz)
    y -= 26
    for x, t in zip(SPALTEN, ["Pos", "Art.-Nr.", "Bezeichnung", "Menge", "Einheit", "Einzelpreis", "Rabatt", "Gesamt"]):
        c.drawString(x, y, t)
    y -= 6
    c.line(40, y, 570, y)
    y -= 14
    for z in zeilen:
        pos, art, bez, menge, einheit, einzel, rabatt, gesamt = z
        werte = [pos, art, bez, menge, einheit, einzel, f"{rabatt} %" if rabatt else "", gesamt]
        for x, t in zip(SPALTEN, werte):
            if t:
                c.drawString(x, y, str(t))
        y -= 13
    y -= 10
    if netto:
        c.drawString(340, y, f"Summe netto {netto} €")
        y -= 13
        c.drawString(340, y, "MwSt 7 % (Lebensmittel)")
    c.showPage()
    c.save()
    return puffer.getvalue()


def test_beleg_pdf(lieferant, nummer, datum, cent, art="ER"):
    """Gültige, lesbare, vollständig künstliche Rechnung bzw. Gutschrift – auf jeder Seite als TESTDOKUMENT gekennzeichnet."""
    betrag = f"{cent / 100:.2f}".replace(".", ",")
    pdf = rechnung_pdf(lieferant, nummer, datum, [("1", "T-001", "Testposition (künstlich)", "1", "Stk", betrag, "", betrag)], netto=betrag,
                       gutschrift=(art == "GS"), zusatz="*** TESTDOKUMENT – vollständig künstlich, keine echte Rechnung ***",
                       kopf_titel=("TESTDOKUMENT – Gutschrift" if art == "GS" else "TESTDOKUMENT – Rechnung"))
    return pdf


def leere_pdf():
    """Eine PDF ohne Text (wie ein Scan ohne Texterkennung)."""
    puffer = io.BytesIO()
    c = canvas.Canvas(puffer, pagesize=A4, pageCompression=0)
    c.rect(50, 50, 300, 400, fill=1)
    c.showPage()
    c.save()
    return puffer.getvalue()


def e_rechnung_cii(lieferant, nummer, datum_yyyymmdd, positionen, art="380"):
    """``positionen``: (Artikelnr, Name, Menge, Einheitencode, Einzelpreis, Gesamt)."""
    zeilen = []
    for i, (art_nr, name, menge, code, einzel, gesamt) in enumerate(positionen, 1):
        zeilen.append(f"""<ram:IncludedSupplyChainTradeLineItem>
  <ram:AssociatedDocumentLineDocument><ram:LineID>{i}</ram:LineID></ram:AssociatedDocumentLineDocument>
  <ram:SpecifiedTradeProduct><ram:SellerAssignedID>{art_nr}</ram:SellerAssignedID><ram:Name>{name}</ram:Name></ram:SpecifiedTradeProduct>
  <ram:SpecifiedLineTradeAgreement><ram:NetPriceProductTradePrice><ram:ChargeAmount>{einzel:.2f}</ram:ChargeAmount></ram:NetPriceProductTradePrice></ram:SpecifiedLineTradeAgreement>
  <ram:SpecifiedLineTradeDelivery><ram:BilledQuantity unitCode="{code}">{menge}</ram:BilledQuantity></ram:SpecifiedLineTradeDelivery>
  <ram:SpecifiedLineTradeSettlement><ram:SpecifiedTradeSettlementLineMonetarySummation><ram:LineTotalAmount>{gesamt:.2f}</ram:LineTotalAmount></ram:SpecifiedTradeSettlementLineMonetarySummation></ram:SpecifiedLineTradeSettlement>
</ram:IncludedSupplyChainTradeLineItem>""")
    summe = sum(p[5] for p in positionen)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100" xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100" xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
<rsm:ExchangedDocument><ram:ID>{nummer}</ram:ID><ram:TypeCode>{art}</ram:TypeCode><ram:IssueDateTime><udt:DateTimeString format="102">{datum_yyyymmdd}</udt:DateTimeString></ram:IssueDateTime></rsm:ExchangedDocument>
<rsm:SupplyChainTradeTransaction>
{''.join(zeilen)}
<ram:ApplicableHeaderTradeAgreement><ram:SellerTradeParty><ram:Name>{lieferant}</ram:Name></ram:SellerTradeParty></ram:ApplicableHeaderTradeAgreement>
<ram:ApplicableHeaderTradeSettlement><ram:SpecifiedTradeSettlementHeaderMonetarySummation><ram:LineTotalAmount>{summe:.2f}</ram:LineTotalAmount></ram:SpecifiedTradeSettlementHeaderMonetarySummation></ram:ApplicableHeaderTradeSettlement>
</rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>""".encode("utf-8")


def zugferd_pdf(xml):
    """Eine minimale PDF, die die E-Rechnung als eingebettete Datei enthält (ohne sichtbaren Text)."""
    strom = zlib.compress(xml)
    teile = [b"%PDF-1.7\n"]
    teile.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    teile.append(b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n")
    teile.append(b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] >>\nendobj\n")
    teile.append(b"4 0 obj\n<< /Type /EmbeddedFile /Subtype /text#2Fxml /Filter /FlateDecode /Length " + str(len(strom)).encode() + b" >>\nstream\n" + strom + b"\nendstream\nendobj\n")
    teile.append(b"trailer\n<< /Root 1 0 R >>\n%%EOF\n")
    return b"".join(teile)
