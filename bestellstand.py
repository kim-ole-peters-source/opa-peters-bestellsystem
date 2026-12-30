"""Aktueller Stand genau einer Shop-Bestellung für den geschützten Bestelllink der Webseite.

Nur lesend und nur auf eine signierte Anfrage des Webservers (gemeinsamer Schlüssel, eigener Signatur-Zweck). Die Antwort enthält keine
Angaben zur Person, keine internen Hinweise und keine Preise je Position."""
import hmac
import re

import kundenbestellungen as kb
import onlineshop as op
import shopregeln as sr

TYP = "bestellstand-v1"
ZWECK_ANFRAGE = b"op-bestellstand-v1\n"
ZWECK_ANTWORT = b"op-bestellstand-antwort-v1\n"


def anfrage_pruefen(geheimnis, roh, signatur):
    return bool(geheimnis) and bool(re.fullmatch(r"[0-9a-f]{64}", signatur or "")) and hmac.compare_digest(sr._signatur(geheimnis, ZWECK_ANFRAGE, roh), signatur)


def antwort_signieren(geheimnis, nonce, inhalt):
    return sr._signatur(geheimnis, ZWECK_ANTWORT, nonce.encode("ascii") + b"\n" + inhalt)


def stand(con, uid, daten, jetzt_ms):
    if not isinstance(daten, dict) or daten.get("typ") != TYP:
        raise op.Fehler("Unbekannte Anfrage.")
    ms, nonce, nr, bestellnummer = (daten.get(k) for k in ("zeit", "nonce", "id", "bestellnummer"))
    if type(ms) is not int or abs(ms - jetzt_ms) > sr.ZEITFENSTER_MS:
        raise op.Fehler("Die Anfrage ist abgelaufen. Bitte die Uhrzeit des Servers prüfen.", "zeit")
    if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise op.Fehler("Ungültige Anfragenummer.")
    if type(nr) is not int or nr <= 0 or not isinstance(bestellnummer, str) or not 0 < len(bestellnummer) <= 100:
        raise op.Fehler("Ungültige Bestellung.")
    # Kennung und Nummer müssen zusammenpassen: Die Webseite benutzt als Kennung je nach Übergabe die interne Nummer oder die Bestellnummer.
    treffer = con.execute("SELECT id, storniert, abholstatus, status, abholdatum, abholzeit, standort, summe FROM kb_bestellungen "
                          "WHERE unternehmen_id=? AND quelle='webshop' AND bestellnummer=? AND fremd_id IN (?,?)", (uid, bestellnummer, str(nr), bestellnummer)).fetchall()
    antwort = {"ok": True, "version": 1, "nonce": nonce, "gefunden": len(treffer) == 1}
    if len(treffer) == 1:
        z = treffer[0]
        antwort.update(
            status="storniert" if z["storniert"] else "abgeholt" if z["abholstatus"] == "abgeholt" else "erledigt" if z["status"] == "erledigt" else "offen",
            abholdatum=z["abholdatum"] or "", abholzeit=z["abholzeit"] or (kb.ZEIT_GENERELL if z["abholdatum"] else ""), standort=z["standort"] or "", summe_cent=round(100 * float(z["summe"] or 0)),
            posten=[{"produkt": p["produkt"], "variante": p["variante"] or "", "menge": p["menge"], "abholdatum": p["abholdatum"] or ""}
                    for p in con.execute("SELECT produkt, variante, menge, abholdatum FROM kb_posten WHERE bestellung_id=? ORDER BY id", (z["id"],))])
    return antwort
