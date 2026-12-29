"""Sammelbearbeitung: mehrere Einträge einer Liste auf einmal bearbeiten, erledigen oder löschen.

Ein Baustein für alle Verwaltungslisten. Es gibt hier bewusst KEINE eigenen Schreibwege: Für jeden ausgewählten Eintrag wird
genau die vorhandene Einzelaktion aufgerufen (gleiche Adresse, gleiche Felder). Dadurch gelten Berechtigungen, Trennung der
Unternehmen, Standortfilter, Löschregeln, Verlauf und Folgeschritte unverändert. Schlägt ein Eintrag fehl, laufen die übrigen
weiter und die Meldung nennt den Grund.

Einbau in eine Liste:  1. Zeile bekommt ``sb.zeile("bereich", kennung)``   2. einmal ``sb.leiste(h, "bereich")`` auf der Seite.
Kästchen, „Alle auswählen“ und die Leiste am unteren Rand macht ``static/sammel.js``.
"""
import html
import re
import traceback
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

PFAD = "/admin/sammel"
HOECHSTENS = 500
TRENNER = "|"
H = {}


def einrichten(**helfer):
    """db, unternehmen, sich, Formular, standorte (-> [(wert, name)]), warengruppen (-> [name]), kategorie_feld(name)"""
    H.update(helfer)


def esc(wert):
    return html.escape(str(wert if wert is not None else ""), quote=True)


# ------------------------------------------------------------------ Beschreibung der Bereiche

def _a(text, pfad, felder, fertig, *, haupt=False, gefahr=False, frage="", eingaben=(), recht="", sonderfall=None):
    """Eine Aktion. ``felder(teile, eingaben)`` liefert die Felder der vorhandenen Einzelaktion."""
    return {"text": text, "pfad": pfad, "felder": felder, "fertig": fertig, "haupt": haupt, "gefahr": gefahr, "frage": frage,
            "eingaben": eingaben, "recht": recht, "sonderfall": sonderfall}


def _e(name, text, typ="text", pflicht=False, optionen=None):
    return {"name": name, "text": text, "typ": typ, "pflicht": pflicht, "optionen": optionen}


def _standorte():
    return H["standorte"]()


def _warengruppen():
    return [(n, n) for n in H["warengruppen"]()]


KB, AU, PR = "/admin/kundenbestellung", "/admin/auftraege/aktion", "/admin/produktion/aktion"
SH, PE = "/admin/shop/aktion", "/admin/personal/aktion/"
SORT = "sortiment.verwalten"


def _loeschen(pfad, felder, **mehr):
    mehr.setdefault("frage", "{n} löschen? Das lässt sich nicht zurücknehmen.")
    return _a("Löschen", pfad, felder, "gelöscht", gefahr=True, **mehr)


def _nur(aktion, feld):
    """Felder einer Aktion, die nur eine Kennung braucht."""
    return lambda t, p: {"aktion": aktion, feld: t[0]}


BEREICHE = {
    "auftraege": {
        "namen": ("Auftrag", "Aufträge"), "tabelle": ("kb_bestellungen", "bestellnummer"), "aktionen": {
            "erledigt": _a("Als erledigt abhaken", KB + "/status", lambda t, p: {"id": t[0], "status": "erledigt"}, "als erledigt abgehakt", haupt=True),
            "offen": _a("Wieder als offen führen", KB + "/status", lambda t, p: {"id": t[0], "status": "offen"}, "wieder geöffnet"),
            "standort": _a("Abholort ändern", AU, lambda t, p: {"aktion": "standort", "id": t[0], "standort": p["standort"]}, "mit neuem Abholort gespeichert",
                           eingaben=(_e("standort", "Neuer Abholort", "auswahl", True, _standorte),)),
            "blatt": _a("Produktionsauftrag (PDF) erstellen", KB + "/produktionsauftrag", lambda t, p: {"id": t[0]}, "mit Produktionsauftrag versehen"),
            "rechnung": _a("Rechnung als erstellt vermerken", AU, _nur("rechnung_erledigt", "id"), "mit erledigter Rechnung vermerkt"),
            "stornieren": _a("Stornieren", AU, lambda t, p: {"aktion": "stornieren", "id": t[0], "grund": p["grund"]}, "storniert", gefahr=True,
                             frage="{n} stornieren? Reservierte Mietgeräte werden dabei wieder frei.", eingaben=(_e("grund", "Grund (nur intern)"),)),
            "wiederherstellen": _a("Stornierung zurücknehmen", AU, _nur("wiederherstellen", "id"), "wiederhergestellt"),
            "loeschen": _a("Endgültig löschen", KB + "/loeschen", lambda t, p: {"id": t[0], "sicher": p["sicher"]}, "gelöscht", gefahr=True,
                           eingaben=(_e("sicher", "Ja, die ausgewählten Aufträge endgültig löschen", "haken", True),))}},
    "produktion": {
        "namen": ("Aufgabe", "Aufgaben"), "tabelle": ("prod_aufgaben", ""), "aktionen": {
            "fertig": _a("Fertig", PR, lambda t, p: {"aktion": "status", "id": t[0], "status": "fertig"}, "als fertig markiert", haupt=True),
            "in_arbeit": _a("In Arbeit", PR, lambda t, p: {"aktion": "status", "id": t[0], "status": "in_arbeit"}, "auf „in Arbeit“ gesetzt", haupt=True),
            "offen": _a("Wieder öffnen", PR, lambda t, p: {"aktion": "status", "id": t[0], "status": "offen"}, "wieder geöffnet"),
            "verschieben": _a("Auf einen anderen Tag verschieben", PR, lambda t, p: {"aktion": "verschieben", "id": t[0], "datum": p["datum"], "grund": p["grund"]}, "verschoben",
                              eingaben=(_e("datum", "Neuer Tag", "datum", True), _e("grund", "Grund (freiwillig)"))),
            "automatisch": _a("Verschiebung zurücknehmen (berechneter Tag)", PR, _nur("automatisch", "id"), "auf den berechneten Tag zurückgesetzt"),
            "stornieren": _a("Stornieren", PR, lambda t, p: {"aktion": "status", "id": t[0], "status": "storniert"}, "storniert", gefahr=True, frage="{n} stornieren?")}},
    "rueckgaben": {
        "namen": ("Rückgabe", "Rückgaben"), "aktionen": {
            "zurueck": _a("Ist zurück", PR, lambda t, p: {"aktion": "rueckgabe", "bestellnummer": t[0], "geraet": t[1], "soll": t[2], "notiz": p["notiz"]}, "als zurück erfasst",
                          eingaben=(_e("notiz", "Notiz (freiwillig)"),)),
            "ruecknahme": _a("Erfassung zurücknehmen", PR, lambda t, p: {"aktion": "rueckgabe_zurueck", "bestellnummer": t[0], "geraet": t[1]}, "zurückgenommen")}},
    "ausnahmen": {"namen": ("Tag", "Tage"), "tabelle": ("shop_produktionsausnahmen", "datum"), "aktionen": {
        "loeschen": _loeschen(PR, _nur("ausnahme_loeschen", "ausnahme_id"), haupt=True)}},
    "uebernahme": {"namen": ("Auftrag", "Aufträge"), "tabelle": ("kb_bestellungen", "bestellnummer"), "aktionen": {
        "uebernehmen": _a("Übernehmen", PR, _nur("uebernehmen", "auftrag"), "übernommen", haupt=True)}},
    "altplan": {"namen": ("Eintrag", "Einträge"), "aktionen": {
        "uebernehmen": _a("Übernehmen", PR, _nur("alt_uebernehmen", "alt_id"), "übernommen", haupt=True)}},
    "produktarten": {"namen": ("Posten", "Posten"), "aktionen": {
        "zuordnen": _a("Produktart zuordnen", PR, lambda t, p: {"aktion": "produktart", "posten_id": t[0], "art": p["art"]}, "zugeordnet",
                       eingaben=(_e("art", "Produktart", "auswahl", True, lambda: H["produktarten"]()),))}},
    "einkauf": {"namen": ("Artikel", "Artikel"), "aktionen": {
        "erledigt": _a("Als bestellt abhaken", "/admin/einkauf/erledigt", lambda t, p: {"item_" + i: "1" for i in t[0].split(",") if i.isdigit()}, "als bestellt abgehakt", haupt=True)}},
    "artikel": {
        "namen": ("Artikel", "Artikel"), "tabelle": ("products", "name"), "aktionen": {
            "gruppe": _a("Warengruppe setzen", "/admin/bulk-products", lambda t, p: {"selected_" + t[0]: "1", H["kategorie_feld"](p["gruppe"]): "1"}, "mit neuer Warengruppe gespeichert",
                         eingaben=(_e("gruppe", "Neue Warengruppe (ersetzt die bisherige)", "auswahl", True, _warengruppen),)),
            "aktivieren": _a("Aktivieren", "/admin/bulk-products", lambda t, p: {"selected_" + t[0]: "1", "bulk_active": "1"}, "aktiviert", haupt=True),
            "deaktivieren": _a("Deaktivieren", "/admin/bulk-products", lambda t, p: {"selected_" + t[0]: "1", "bulk_active": "0"}, "deaktiviert", haupt=True),
            "loeschen": _loeschen("/admin/bulk-products", lambda t, p: {"selected_" + t[0]: "1", "bulk_action": "delete"},
                                  frage="{n} löschen? Artikel, die in Bestellungen, Rezepten oder Inventuren vorkommen, werden nur deaktiviert.",
                                  sonderfall=("0 Produkt(e) gelöscht", "nur deaktiviert, weil sie noch verwendet werden"))}},
    "warengruppen": {"namen": ("Warengruppe", "Warengruppen"), "aktionen": {
        "loeschen": _loeschen("/admin/delete-category", lambda t, p: {"name": t[0]}, haupt=True, frage="{n} löschen? Gruppen mit Produkten bleiben bestehen.")}},
    "lieferanten": {"namen": ("Lieferant", "Lieferanten"), "tabelle": ("stamm_lieferanten", "name"), "aktionen": {
        "aktivieren": _a("Aktivieren", "/admin/lieferanten/aktiv", lambda t, p: {"id": t[0], "aktiv": "1"}, "aktiviert", haupt=True),
        "deaktivieren": _a("Deaktivieren", "/admin/lieferanten/aktiv", lambda t, p: {"id": t[0], "aktiv": "0"}, "deaktiviert", haupt=True)}},
    "gebinde": {"namen": ("Gebindegröße", "Gebindegrößen"), "aktionen": {
        "bestaetigen": _a("Vorgeschlagene Größe bestätigen", "/admin/stammdaten/gebinde-bestaetigen",
                          lambda t, p: {"vorschlag_id": t[0], "zeile_id": t[1], "inhalt_menge": t[2], "inhalt_einheit": t[3]}, "bestätigt", haupt=True,
                          frage="{n} mit den gespeicherten Vorschlägen bestätigen? Abweichungen bitte einzeln eintragen.")}},
    "hinweise": {"namen": ("Hinweis", "Hinweise"), "tabelle": ("stamm_vorschlaege", ""), "aktionen": {
        "ignorieren": _a("Ignorieren", "/admin/stammdaten/vorschlag", lambda t, p: {"vorschlag_id": t[0]}, "als geprüft vermerkt", haupt=True)}},
    "rezepte": {"namen": ("Rezept", "Rezepte"), "tabelle": ("rezepte", "name"), "aktionen": {
        "loeschen": _loeschen("/admin/kalkulation/rezept/loeschen", lambda t, p: {"rezept_id": t[0]}, haupt=True, frage="{n} samt Zutatenliste löschen? Das lässt sich nicht zurücknehmen.")}},
    "auswirkungen": {"namen": ("Preisänderung", "Preisänderungen"), "tabelle": ("kalk_auswirkungen", "rezept_name"), "aktionen": {
        "gesehen": _a("Zur Kenntnis genommen", "/admin/kalkulation/auswirkungen/aktion", _nur("gesehen", "id"), "zur Kenntnis genommen", haupt=True),
        "uebernehmen": _a("Empfohlene Preise übernehmen", "/admin/kalkulation/auswirkungen/aktion",
                          lambda t, p: {"aktion": "uebernehmen", "id": t[0], "kennung": t[1], **({"shop_mit": "1"} if p["shop_mit"] else {})}, "mit empfohlenem Preis übernommen",
                          frage="Empfohlene Verkaufspreise für {n} übernehmen?", eingaben=(_e("shop_mit", "auch im verknüpften Shop-Produkt (nur dort, nicht auf der Website)", "haken"),))}},
    "inventuren": {"namen": ("Inventur", "Inventuren"), "tabelle": ("inventuren", "titel"), "aktionen": {
        "loeschen": _loeschen("/admin/inventur/status", lambda t, p: {"inventur_id": t[0], "aktion": "loeschen"}, haupt=True,
                              frage="{n} samt gezählten Mengen löschen? Das lässt sich nicht zurückholen.")}},
    "shop_produkte": {
        "namen": ("Produkt", "Produkte"), "tabelle": ("shop_produkte", "name"), "aktionen": {
            "zeigen": _a("Im Shop zeigen", SH, lambda t, p: {"aktion": "produkt_sichtbar", "id": t[0], "sichtbar": "1"}, "im Shop eingeschaltet", haupt=True, recht=SORT),
            "verstecken": _a("Verstecken", SH, lambda t, p: {"aktion": "produkt_sichtbar", "id": t[0], "sichtbar": "0"}, "versteckt", haupt=True, recht=SORT),
            "loeschen": _loeschen(SH, _nur("produkt_loeschen", "id"), recht=SORT, frage="{n} aus dem Shop entfernen? Gespeicherte Bestellungen bleiben unverändert.")}},
    "shop_sperrtage": {"namen": ("Sperrtag", "Sperrtage"), "tabelle": ("shop_sperrtage", "datum"), "aktionen": {
        "loeschen": _loeschen(SH, _nur("sperre_loeschen", "sperr_id"), haupt=True, recht=SORT)}},
    "shop_rabatte": {"namen": ("Rabatt", "Rabatte"), "tabelle": ("shop_rabatte", "bezeichnung"), "aktionen": {
        "loeschen": _loeschen(SH, _nur("rabatt_loeschen", "rabatt_id"), haupt=True, recht=SORT)}},
    "shop_abholzeiten": {"namen": ("Abholzeit", "Abholzeiten"), "tabelle": ("shop_abholzeiten", ""), "aktionen": {
        "loeschen": _loeschen(SH, _nur("abholzeit_loeschen", "regel_id"), haupt=True, recht=SORT)}},
    "shop_geraete": {"namen": ("Gerät", "Geräte"), "tabelle": ("shop_geraete", "name"), "aktionen": {
        "aktivieren": _a("Aktivieren", SH, lambda t, p: {"aktion": "geraet_aktiv", "geraet_id": t[0], "aktiv": "1"}, "aktiviert", haupt=True, recht=SORT),
        "stilllegen": _a("Stilllegen", SH, lambda t, p: {"aktion": "geraet_aktiv", "geraet_id": t[0], "aktiv": "0"}, "stillgelegt", haupt=True, recht=SORT)}},
    "shop_blockaden": {"namen": ("Sperre", "Sperren"), "tabelle": ("shop_reservierungen", "notiz"), "aktionen": {
        "aufheben": _a("Aufheben", SH, _nur("blockade_loeschen", "res_id"), "aufgehoben", haupt=True, gefahr=True, frage="{n} aufheben?", recht=SORT)}},
    "shop_tagesregeln": {"namen": ("Regel", "Regeln"), "tabelle": ("shop_tagesregeln", ""), "aktionen": {
        "loeschen": _loeschen(SH, _nur("tagesregel_loeschen", "nummer"), haupt=True, recht=SORT, frage="{n} löschen? Bestehende Bestellungen bleiben unverändert.")}},
    "shop_rabattstufen": {"namen": ("Rabattstufe", "Rabattstufen"), "tabelle": ("shop_rabatte", "bezeichnung"), "aktionen": {
        "loeschen": _loeschen(SH, _nur("rabattgruppe_loeschen", "nummer"), haupt=True, recht=SORT)}},
    "shop_aktionen": {"namen": ("Aktion", "Aktionen"), "tabelle": ("shop_aktionen", "name"), "aktionen": {
        "freigeben": _a("Freigeben", SH, lambda t, p: {"aktion": "verkaufsaktion_status", "nummer": t[0], "status": "freigegeben"}, "freigegeben", haupt=True, recht=SORT,
                        frage="{n} freigeben? Beginn und Ende laufen danach von selbst."),
        "entwurf": _a("Zurück zum Entwurf", SH, lambda t, p: {"aktion": "verkaufsaktion_status", "nummer": t[0], "status": "entwurf"}, "auf Entwurf gesetzt", recht=SORT),
        "beenden": _a("Beenden", SH, lambda t, p: {"aktion": "verkaufsaktion_status", "nummer": t[0], "status": "beendet"}, "beendet", gefahr=True, frage="{n} beenden?", recht=SORT)}},
    "tagesaufgaben": {"namen": ("Aufgabe", "Aufgaben"), "aktionen": {
        "aktivieren": _a("Überall aktivieren", "/admin/aufgaben/gruppe-aktiv", lambda t, p: {"schluessel": t[0], "active": "1"}, "aktiviert", haupt=True),
        "pausieren": _a("Überall pausieren", "/admin/aufgaben/gruppe-aktiv", lambda t, p: {"schluessel": t[0], "active": "0"}, "pausiert", haupt=True),
        "loeschen": _loeschen("/admin/aufgaben/gruppe-loeschen", lambda t, p: {"schluessel": t[0]}, frage="{n} bei allen Standorten löschen?")}},
    "cockpit": {"namen": ("Eintrag", "Einträge"), "aktionen": {
        "zeigen": _a("Anzeigen", "/admin/aufgaben/aktiv", lambda t, p: {"art": t[0], "location_id": t[1], "item_id": t[2], "active": "1"}, "eingeblendet", haupt=True),
        "ausblenden": _a("Ausblenden", "/admin/aufgaben/aktiv", lambda t, p: {"art": t[0], "location_id": t[1], "item_id": t[2], "active": "0"}, "ausgeblendet", haupt=True),
        "loeschen": _loeschen("/admin/aufgaben/loeschen", lambda t, p: {"art": t[0], "location_id": t[1], "item_id": t[2]})}},
    "nachrichten": {"namen": ("Gespräch", "Gespräche"), "aktionen": {
        "gelesen": _a("Als gelesen markieren", "/admin/messages/gelesen", lambda t, p: {"location_id": t[0], "recipient_name": t[1]}, "als gelesen markiert", haupt=True)}},
    "meldungen": {"namen": ("Meldung", "Meldungen"), "aktionen": {
        "gelesen": _a("Als gelesen markieren", "/admin/benachrichtigungen/aktion/gelesen", lambda t, p: {"id": t[0]}, "als gelesen markiert", haupt=True),
        "ungelesen": _a("Als ungelesen markieren", "/admin/benachrichtigungen/aktion/ungelesen", lambda t, p: {"id": t[0]}, "als ungelesen markiert", haupt=True)}},
    "arbeitszeiten": {
        "namen": ("Arbeitszeit", "Arbeitszeiten"), "tabelle": ("time_entries", "employee_name"), "aktionen": {
            "bestaetigen": _a("Bestätigen", PE + "bestaetigen", lambda t, p: {"id": t[0], "version": t[1], **({"trotz": "1"} if p["trotz"] else {})}, "bestätigt",
                              eingaben=(_e("trotz", "auch auffällige Zeiten bestätigen", "haken"),)),
            "stornieren": _a("Stornieren", PE + "stornieren", lambda t, p: {"id": t[0], "version": t[1], "grund": p["grund"]}, "storniert", gefahr=True,
                             frage="{n} stornieren?", eingaben=(_e("grund", "Begründung", pflicht=True),))}},
    "abwesenheiten": {
        "namen": ("Abwesenheit", "Abwesenheiten"), "tabelle": ("pers_abwesenheit", ""), "aktionen": {
            "genehmigen": _a("Genehmigen", PE + "abw-entscheiden", lambda t, p: {"aid": t[0], "entscheidung": "genehmigt"}, "genehmigt", haupt=True),
            "ablehnen": _a("Ablehnen", PE + "abw-entscheiden", lambda t, p: {"aid": t[0], "entscheidung": "abgelehnt", "grund": p["grund"]}, "abgelehnt", eingaben=(_e("grund", "Begründung (freiwillig)"),)),
            "zuruecknehmen": _a("Genehmigung zurücknehmen", PE + "abw-entscheiden", lambda t, p: {"aid": t[0], "entscheidung": "storniert", "grund": p["grund"]}, "zurückgenommen", gefahr=True,
                                eingaben=(_e("grund", "Begründung", pflicht=True),))}},
    "mitarbeiter": {
        "namen": ("Person", "Personen"), "aktionen": {
            "deaktivieren": _a("Deaktivieren (Verlauf bleibt erhalten)", PE + "aktiv", lambda t, p: {"id": t[0], "aktiv": "0", "austritt": p["austritt"]}, "deaktiviert", gefahr=True,
                               frage="{n} deaktivieren? Alle bisherigen Daten bleiben erhalten.", eingaben=(_e("austritt", "Austrittsdatum (freiwillig)", "datum"),)),
            "aktivieren": _a("Aktivieren", PE + "aktiv", lambda t, p: {"id": t[0], "aktiv": "1"}, "aktiviert")}},
    "geraete": {"namen": ("Gerät", "Geräte"), "aktionen": {
        "sperren": _a("Sperren", "/admin/geraete/sperren", lambda t, p: {"id": t[0], "gesperrt": "1"}, "gesperrt", haupt=True, gefahr=True, recht="geraete.verwalten",
                      frage="{n} sperren? Laufende Anmeldungen auf diesen Geräten enden sofort."),
        "freigeben": _a("Freigeben", "/admin/geraete/sperren", lambda t, p: {"id": t[0], "gesperrt": "0"}, "freigegeben", haupt=True, recht="geraete.verwalten")}},
    "sitzungen": {"namen": ("Sitzung", "Sitzungen"), "aktionen": {
        "beenden": _a("Beenden", "/admin/sitzungen/widerrufen", lambda t, p: {"id": t[0]}, "beendet", haupt=True, gefahr=True, frage="{n} beenden?")}},
}


# ------------------------------------------------------------------ Anzeige

def zeile(bereich, *teile):
    """Attribut für eine auswählbare Zeile oder Karte."""
    if bereich not in BEREICHE:
        raise KeyError(bereich)
    return f' data-sammel="{esc(bereich + ":" + TRENNER.join(str(t) for t in teile))}"'


def _erlaubt(h, aktion):
    pfad = aktion["pfad"]
    if not h.is_admin() or h.notzugang_gesperrt(PFAD) or h.notzugang_gesperrt(pfad) or h.ap09_rechte_fehlen(pfad):
        return False
    noetig = h.ap05_recht_fuer(pfad)
    return (not noetig or h.darf(noetig)) and (not aktion["recht"] or h.darf(aktion["recht"]))


def _rueckweg(pfad):
    """Nur Verwaltungsseiten dieses Programms, ohne die Meldung der vorigen Aktion."""
    pfad = str(pfad or "")
    if len(pfad) > 2000 or not re.fullmatch(r"/admin(/[A-Za-z0-9_-]+)*(\?[^\s\\#<>\"']*)?", pfad):
        return "/admin"
    teile = urlsplit(pfad)
    rest = [(k, v) for k, v in parse_qsl(teile.query) if k not in ("msg", "error", "pdf")]
    return teile.path + ("?" + urlencode(rest) if rest else "")


def _eingabe(e):
    pflicht = " required" if e["pflicht"] else ""
    if e["typ"] == "haken":
        return f'<label class="vw-haken-zeile"><input type="checkbox" name="{e["name"]}" value="ja"{pflicht}> {esc(e["text"])}</label>'
    if e["typ"] == "auswahl":
        wahl = "".join(f'<option value="{esc(w)}">{esc(n)}</option>' for w, n in e["optionen"]() if w)
        return f'<label>{esc(e["text"])}<select name="{e["name"]}"{pflicht}><option value="">– bitte wählen –</option>{wahl}</select></label>'
    art = "date" if e["typ"] == "datum" else "text"
    return f'<label>{esc(e["text"])}{" *" if e["pflicht"] else ""}<input type="{art}" name="{e["name"]}" maxlength="200"{pflicht}></label>'


def _formular(bereich, kennung, a, zurueck, klasse):
    frage = f' data-sammel-frage="{esc(a["frage"])}"' if a["frage"] else ""
    return (f'<form method="post" action="{PFAD}" data-sammel-form data-ohne-schutz{frage}><input type="hidden" name="bereich" value="{bereich}">'
            f'<input type="hidden" name="aktion" value="{kennung}"><input type="hidden" name="zurueck" value="{esc(zurueck)}">'
            f'{"".join(_eingabe(e) for e in a["eingaben"])}<button type="submit" class="{klasse}">{esc(a["text"])}</button></form>')


def leiste(h, bereich):
    """Leiste am unteren Rand samt Fenster mit den weiteren Aktionen. Leer, wenn das Konto hier nichts ändern darf."""
    b = BEREICHE[bereich]
    erlaubt = [(k, a) for k, a in b["aktionen"].items() if _erlaubt(h, a)]
    if not erlaubt:
        return ""
    zurueck = _rueckweg(h.path)
    direkt = [(k, a) for k, a in erlaubt if a["haupt"] and not a["eingaben"]]
    weitere = [(k, a) for k, a in erlaubt if (k, a) not in direkt]
    knoepfe = "".join(_formular(bereich, k, a, zurueck, "vw-gefahr-hell" if a["gefahr"] else "vw-hell") for k, a in direkt)
    fenster = ""
    if weitere:
        knoepfe += f'<button type="button" class="vw-hell" data-sammel-mehr>{"Weitere Aktionen" if direkt else "Bearbeiten"} …</button>'
        fenster = (f'<dialog class="vw-dialog op-sammel-dialog" id="sammel-{bereich}" aria-label="Auswahl bearbeiten"><div class="vw-dialog-kopf"><h3 data-sammel-titel>Auswahl bearbeiten</h3>'
                   '<button type="button" class="vw-zu" data-sammel-zu aria-label="Schließen">×</button></div>'
                   + "".join(_formular(bereich, k, a, zurueck, "danger" if a["gefahr"] else "button") for k, a in weitere) + "</dialog>")
    ein, mehr = b["namen"]
    return (f'<div class="op-sammel" data-sammel-bereich="{bereich}" data-ein="{esc(ein)}" data-mehr="{esc(mehr)}" data-hoechstens="{HOECHSTENS}">'
            f'<div class="vw-massenleiste op-sammel-leiste" role="region" aria-label="Sammelbearbeitung" hidden><span data-sammel-zahl aria-live="polite"></span>{knoepfe}'
            f'<button type="button" class="vw-leise" data-sammel-auf>Aufheben</button></div>{fenster}</div>')


# ------------------------------------------------------------------ Ausführung

def _einzeln(h, pfad, felder):
    """Führt die vorhandene Einzelaktion aus und fängt ihre Antwort (immer eine Weiterleitung) ab. -> (ok, Text)"""
    antwort = []
    form = H["Formular"](felder)
    form.alle = {k: [v] for k, v in felder.items()}
    h._op_form_puffer = form
    ersetzt = {"redirect": lambda ziel: antwort.append(ziel)}
    ersetzt.update({n: (lambda *a, **k: antwort.append(None)) for n in ("send_html", "send_json", "send_bytes", "send_error")})
    h.__dict__.update(ersetzt)
    try:
        h._post_verteilen(None, pfad)
    except PermissionError as e:
        return False, str(e) or "Dafür fehlt die Berechtigung."
    except Exception:                       # ein unerwarteter Fehler bei einem Eintrag darf die übrigen nicht ohne Rückmeldung abbrechen
        traceback.print_exc()
        return False, "Unerwarteter Fehler, bitte einzeln öffnen und prüfen."
    finally:
        for n in ersetzt:
            h.__dict__.pop(n, None)
        h._op_form_puffer = None
    if not antwort or antwort[0] is None or antwort[0].startswith("/admin/login"):
        return False, "Die Aktion wurde nicht ausgeführt."
    werte = parse_qs(urlsplit(antwort[0]).query)
    if werte.get("error"):
        return False, werte["error"][0]
    return True, (werte.get("msg") or [""])[0]


def _vorhanden(tabelle, namensfeld, kennungen):
    """Kennung -> Anzeigename, nur Einträge des eigenen Unternehmens (und der erlaubten Standorte)."""
    zahlen = [int(k) for k in kennungen if k.isdigit() and len(k) < 16]
    gefunden = {}
    con = H["db"]()
    try:
        for i in range(0, len(zahlen), 400):
            teil = zahlen[i:i + 400]
            for z in con.execute(f"SELECT id, {namensfeld or 'id'} AS name FROM {tabelle} WHERE unternehmen_id=? AND id IN ({','.join('?' * len(teil))})", [H["unternehmen"](), *teil]):
                gefunden[str(z["id"])] = str(z["name"] or "") if namensfeld else ""
    finally:
        con.close()
    return gefunden


def _anzahl(n, namen):
    return f"{n} {namen[0] if n == 1 else namen[1]}"


def aktion(h, form, wer):
    """-> (Ziel, Meldung, Fehler)"""
    ziel = _rueckweg(form.get("zurueck"))
    bereich, kennung = str(form.get("bereich") or ""), str(form.get("aktion") or "")
    b = BEREICHE.get(bereich)
    a = b["aktionen"].get(kennung) if b else None
    if not a:
        return ziel, "", "Diese Sammelaktion gibt es nicht."
    if not _erlaubt(h, a):
        return ziel, "", "Dafür fehlt die Berechtigung."
    werte = list(dict.fromkeys(str(x) for x in (getattr(form, "alle", None) or {}).get("id", []) if isinstance(x, str) and x))
    if not werte:
        return ziel, "", "Bitte zuerst mindestens einen Eintrag auswählen."
    if len(werte) > HOECHSTENS:
        return ziel, "", f"Bitte höchstens {HOECHSTENS} Einträge auf einmal auswählen. Es wurde nichts geändert."
    eingaben = {}
    for e in a["eingaben"]:
        w = form.get(e["name"])
        w = w.strip()[:200] if isinstance(w, str) else ""
        if e["typ"] == "auswahl" and w and w not in {str(x) for x, _ in e["optionen"]()}:
            return ziel, "", f"Unbekannte Auswahl bei „{e['text']}“. Es wurde nichts geändert."
        if e["pflicht"] and not w:
            return ziel, "", f"Bitte „{e['text']}“ angeben. Es wurde nichts geändert."
        eingaben[e["name"]] = w
    teile = {w: w.split(TRENNER) for w in werte}
    bekannt = _vorhanden(*b["tabelle"], [t[0] for t in teile.values()]) if b.get("tabelle") else None
    ok, sonder, gruende, achtung = 0, 0, {}, []
    for w, t in teile.items():
        if bekannt is not None and t[0] not in bekannt:
            erfolg, text = False, "Diesen Eintrag gibt es nicht (mehr)."
        else:
            try:
                felder = a["felder"](t, eingaben)
            except IndexError:
                felder = None
            erfolg, text = _einzeln(h, a["pfad"], felder) if felder else (False, "Diesen Eintrag gibt es nicht (mehr).")
        if not erfolg:
            gruende.setdefault(text, []).append((bekannt or {}).get(t[0], ""))
        elif a["sonderfall"] and a["sonderfall"][0] in text:
            sonder += 1
        else:
            ok += 1
        if erfolg and "ACHTUNG" in text:
            achtung.append(text[text.index("ACHTUNG"):])
    fehl = sum(len(v) for v in gruende.values())
    H["sich"].protokollieren(wer, "Sammelbearbeitung", b["namen"][1], a["text"], nachher=f"{ok + sonder} ausgeführt, {fehl} nicht ausgeführt",
                             unternehmen_id=H["unternehmen"](), quelle="Sammelbearbeitung")
    meldung = f"{_anzahl(ok, b['namen'])} {a['fertig']}." if ok else ""
    if sonder:
        meldung += f" {_anzahl(sonder, b['namen'])} {a['sonderfall'][1]}."
    fehler = ""
    if fehl:
        punkte = []
        for text, namen in list(gruende.items())[:4]:
            namen = [n for n in namen if n]
            wer_alles = (", ".join(namen[:4]) + (f" und {len(namen) - 4} weitere" if len(namen) > 4 else "") + ": ") if namen else ""
            punkte.append(wer_alles + text)
        fehler = f"{_anzahl(fehl, b['namen'])} nicht geändert. " + " ".join(punkte)
    if achtung:
        fehler = (fehler + " " + " ".join(dict.fromkeys(achtung))).strip()
    return ziel, meldung.strip(), fehler[:900]
