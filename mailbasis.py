#!/usr/bin/env python3
"""AP07 – gemeinsame technische Grundlage für E-Mail und Dokumentablage (auch für AP09 und AP10).

* Ein Mail-Bestand (``mail_nachrichten``), ein Dokumentbestand (``doc_ablage``): jede Nachricht (Message-ID) und jede Datei
  (Prüfsumme) wird genau einmal gespeichert, auch wenn sie mehrfach abgeholt wird.
* Zwei getrennte Bereiche: ``auftrag`` (Kundenkommunikation zu Aufträgen) und ``buchhaltung`` (vertrauliche Belege). Jeder
  Zugriff prüft Bereich und Recht; Aufträge sehen nie Buchhaltungsbelege und umgekehrt.
* Zugangsdaten stehen NIE im Programm oder in Git: nur in einer geschützten Datei außerhalb des Repositorys
  (Umgebungsvariable ``OP_MAIL_KONTEN_DATEI``, JSON, Rechte 600) oder direkt in Umgebungsvariablen.
* Alles, was in Mails steht (Text, Betreff, Anhänge), ist nicht vertrauenswürdige Fremddaten: Ausgabe immer maskiert, Anhänge nur
  als Download über eine geschützte Adresse, nie ausgeführt oder eingebettet.
* Der echte Versand und Abruf (IMAP/SMTP bei STRATO) ist als Anschluss ``Postfach`` gekapselt; in Tests dient ein simuliertes
  Postfach. Der Betrieb mit dem echten STRATO-Server ist NICHT praktisch geprüft.
"""
import email
import email.policy
import hashlib
import json
import os
import re
from datetime import datetime
from email.message import EmailMessage
from email.utils import getaddresses, make_msgid, parsedate_to_datetime

import datenbank as dbk

DB_PFAD = None
ABLAGE = None
H = {}
BEREICHE = ("auftrag", "buchhaltung")
MAX_ANHANG = 15 * 1024 * 1024
ERLAUBTE_ENDUNGEN = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".txt", ".csv", ".xlsx", ".docx", ".doc", ".xls", ".odt", ".zip"}


class Fehler(Exception):
    pass


def init(db_pfad, ablage_ordner, helfer=None):
    global DB_PFAD, ABLAGE
    DB_PFAD, ABLAGE = db_pfad, ablage_ordner
    H.update(helfer or {})
    os.makedirs(ABLAGE, exist_ok=True)
    con = dbk.verbinden(DB_PFAD)
    try:
        with dbk.transaktion(con):
            struktur(con)
    finally:
        con.close()


def struktur(con):
    con.execute("""CREATE TABLE IF NOT EXISTS doc_ablage (
        id INTEGER PRIMARY KEY AUTOINCREMENT, bereich TEXT NOT NULL, pruefsumme TEXT NOT NULL, dateiname TEXT,
        typ TEXT, groesse INTEGER, pfad TEXT NOT NULL, erstellt_am TEXT NOT NULL, UNIQUE(bereich, pruefsumme))""")
    con.execute("""CREATE TABLE IF NOT EXISTS mail_nachrichten (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, konto TEXT NOT NULL,
        message_id TEXT NOT NULL, in_reply_to TEXT, referenzen TEXT, richtung TEXT NOT NULL, bereich TEXT NOT NULL DEFAULT 'auftrag',
        absender TEXT, empfaenger TEXT, betreff TEXT, datum TEXT, text TEXT, bestellung_id INTEGER,
        zuordnung_status TEXT NOT NULL DEFAULT 'offen', vorschlag TEXT, zuordnung_grund TEXT, importiert_am TEXT NOT NULL,
        UNIQUE(konto, message_id))""")
    con.execute("CREATE INDEX IF NOT EXISTS mail_best ON mail_nachrichten(bestellung_id)")
    con.execute("""CREATE TABLE IF NOT EXISTS mail_anhaenge (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nachricht_id INTEGER NOT NULL, dokument_id INTEGER NOT NULL, dateiname TEXT, typ TEXT, groesse INTEGER)""")
    con.execute("""CREATE TABLE IF NOT EXISTS mail_vorlagen (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, name TEXT NOT NULL, betreff TEXT, text TEXT NOT NULL)""")
    if not con.execute("SELECT 1 FROM mail_vorlagen LIMIT 1").fetchone():
        for name, betreff, text in [
            ("Abholinformation", "Ihre Abholung {bestellnummer}", "Guten Tag {kunde_name},\n\nIhre Bestellung {bestellnummer} können Sie am {abholdatum} {abholzeit} in {standort} abholen.\n\nViele Grüße\nOpa Peters"),
            ("Änderung bestätigt", "Ihre Bestellung {bestellnummer}", "Guten Tag {kunde_name},\n\nwir haben Ihre Bestellung {bestellnummer} wie besprochen angepasst.\n\nViele Grüße\nOpa Peters"),
            ("Rückfrage", "Rückfrage zu {bestellnummer}", "Guten Tag {kunde_name},\n\nzu Ihrer Bestellung {bestellnummer} haben wir eine Rückfrage:\n\n\n\nViele Grüße\nOpa Peters"),
            ("Reservierung Vitrine", "Ihre Reservierung {bestellnummer}", "Guten Tag {kunde_name},\n\nIhre Vitrine ist reserviert. Abholung am {abholdatum} ab 12:00 Uhr, Rückgabe {rueckgabe}.\n\nViele Grüße\nOpa Peters"),
        ]:
            con.execute("INSERT INTO mail_vorlagen (name, betreff, text) VALUES (?,?,?)", (name, betreff, text))


def _con():
    return dbk.verbinden(DB_PFAD)


def jetzt():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ Zugangsdaten (nur aus geschützter Quelle)

def konten_laden():
    """{kontoname: {imap_host, imap_port, smtp_host, smtp_port, benutzer, passwort, absender, bereich}}.
    Quelle ausschließlich: Datei aus OP_MAIL_KONTEN_DATEI (nicht lesbar für andere) – nie aus dem Repository."""
    pfad = os.environ.get("OP_MAIL_KONTEN_DATEI", "")
    if not pfad or not os.path.isfile(pfad):
        return {}
    if os.stat(pfad).st_mode & 0o077:
        raise Fehler("Die Datei mit den Mail-Zugangsdaten ist für andere lesbar. Bitte Rechte auf 600 setzen.")
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ Anschluss (echt und simuliert)

class Postfach:
    """Schnittstelle. ``abrufen`` liefert Roh-Nachrichten (bytes) mit Ordnername; ``senden`` verschickt; ``in_gesendet_ablegen`` legt eine Kopie ab."""
    smtp_legt_ab = False

    def abrufen(self, ordner="INBOX"):
        raise NotImplementedError

    def senden(self, nachricht):
        raise NotImplementedError

    def in_gesendet_ablegen(self, nachricht):
        raise NotImplementedError

    def gesendet_enthaelt(self, message_id):
        raise NotImplementedError


class SimuliertesPostfach(Postfach):
    """Für Tests: nur im Speicher, nichts verlässt den Rechner."""

    def __init__(self, smtp_legt_ab=False, sende_fehler=False):
        self.eingang, self.gesendet, self.ausgang = [], [], []
        self.smtp_legt_ab = smtp_legt_ab
        self.sende_fehler = sende_fehler

    def abrufen(self, ordner="INBOX"):
        return list(self.eingang if ordner == "INBOX" else self.gesendet)

    def senden(self, nachricht):
        if self.sende_fehler:
            raise OSError("Versand gestört (Test)")
        self.ausgang.append(nachricht)
        if self.smtp_legt_ab:
            self.gesendet.append(nachricht.as_bytes())

    def in_gesendet_ablegen(self, nachricht):
        self.gesendet.append(nachricht.as_bytes())

    def gesendet_enthaelt(self, message_id):
        return any(message_id.encode() in raw for raw in self.gesendet)


class ImapSmtpPostfach(Postfach):
    """Echter Anschluss (STRATO). NICHT praktisch geprüft. Nutzt ausschließlich verschlüsselte Verbindungen (SSL/TLS)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.smtp_legt_ab = bool(cfg.get("smtp_legt_ab", False))

    def abrufen(self, ordner="INBOX"):
        import imaplib
        c = self.cfg
        m = imaplib.IMAP4_SSL(c["imap_host"], int(c.get("imap_port", 993)))
        try:
            m.login(c["benutzer"], c["passwort"])
            m.select(ordner, readonly=True)
            _, daten = m.search(None, "ALL")
            roh = []
            for nr in (daten[0].split() if daten and daten[0] else []):
                _, teil = m.fetch(nr, "(BODY.PEEK[])")
                roh.append(teil[0][1])
            return roh
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def senden(self, nachricht):
        import smtplib
        c = self.cfg
        with smtplib.SMTP_SSL(c["smtp_host"], int(c.get("smtp_port", 465))) as s:
            s.login(c["benutzer"], c["passwort"])
            s.send_message(nachricht)

    def in_gesendet_ablegen(self, nachricht):
        import imaplib, time
        c = self.cfg
        m = imaplib.IMAP4_SSL(c["imap_host"], int(c.get("imap_port", 993)))
        try:
            m.login(c["benutzer"], c["passwort"])
            m.append(c.get("gesendet_ordner", "Sent"), "\\Seen", imaplib.Time2Internaldate(time.time()), nachricht.as_bytes())
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def gesendet_enthaelt(self, message_id):
        return any(message_id.encode() in raw for raw in self.abrufen(self.cfg.get("gesendet_ordner", "Sent")))


# ------------------------------------------------------------------ Dokumentablage (eine Kopie je Datei und Bereich)

def _sauberer_name(name):
    name = os.path.basename(str(name or "datei")).replace("\x00", "")
    name = re.sub(r"[^\w.\- ]", "_", name, flags=re.UNICODE).strip(" .") or "datei"
    return name[:120]


def dokument_ablegen(bereich, daten, dateiname, typ="", con=None):
    if bereich not in BEREICHE:
        raise Fehler("Unbekannter Bereich.")
    if len(daten) > MAX_ANHANG:
        raise Fehler("Datei zu groß.")
    summe = hashlib.sha256(daten).hexdigest()
    eigene = con is None
    con = con or _con()
    try:
        z = con.execute("SELECT id FROM doc_ablage WHERE bereich=? AND pruefsumme=?", (bereich, summe)).fetchone()
        if z:
            return z["id"], False
        ordner = os.path.join(ABLAGE, bereich, summe[:2])
        os.makedirs(ordner, exist_ok=True)
        pfad = os.path.join(ordner, summe)                 # Dateiname auf der Platte = Prüfsumme, nie der Name aus der Mail
        with open(pfad, "wb") as f:
            f.write(daten)
        os.chmod(pfad, 0o600)
        cur = con.execute("INSERT INTO doc_ablage (bereich, pruefsumme, dateiname, typ, groesse, pfad, erstellt_am) VALUES (?,?,?,?,?,?,?)",
                          (bereich, summe, _sauberer_name(dateiname), typ, len(daten), pfad, jetzt()))
        if eigene:
            con.commit()
        return cur.lastrowid, True
    finally:
        if eigene:
            con.close()


def anhang_holen(anhang_id, erlaubte_bereiche, standort_bestellung_ids=None):
    """Liefert (Bytes, Dateiname) – nur wenn der Bereich erlaubt ist (und ggf. der Auftrag zum Standort gehört). Sonst Fehler."""
    con = _con()
    try:
        z = con.execute("""SELECT a.dateiname, d.pfad, d.bereich, n.bestellung_id, n.unternehmen_id FROM mail_anhaenge a
                           JOIN doc_ablage d ON d.id=a.dokument_id JOIN mail_nachrichten n ON n.id=a.nachricht_id WHERE a.id=?""", (anhang_id,)).fetchone()
    finally:
        con.close()
    if not z or z["bereich"] not in erlaubte_bereiche or int(z["unternehmen_id"]) != int(H["unternehmen"]()):
        raise Fehler("Kein Zugriff.")
    if standort_bestellung_ids is not None and z["bestellung_id"] not in standort_bestellung_ids:
        raise Fehler("Kein Zugriff.")
    if os.path.realpath(z["pfad"]).startswith(os.path.realpath(ABLAGE) + os.sep) is False:
        raise Fehler("Kein Zugriff.")
    with open(z["pfad"], "rb") as f:
        return f.read(), z["dateiname"]


# ------------------------------------------------------------------ Einlesen und Zuordnen

NUMMER = re.compile(r"\b(OPS-[A-Z0-9-]{4,}|M-[A-F0-9]{8}|[A-Z]{1,4}-?\d{3,}[A-Z0-9-]*)\b")


def _adressen(wert):
    return [a.lower() for _, a in getaddresses([str(wert or "")]) if a]


def _text_von(msg):
    teil = msg.get_body(preferencelist=("plain",))
    if teil is not None:
        try:
            return teil.get_content()[:50000]
        except Exception:
            return ""
    teil = msg.get_body(preferencelist=("html",))
    if teil is not None:
        try:
            return re.sub(r"<[^>]+>", " ", teil.get_content())[:50000]       # nur Text; nie als HTML ausgeliefert
        except Exception:
            return ""
    return ""


def kandidaten(con, absender, betreff, text, in_reply_to, referenzen, eigene_nachrichten=True):
    """-> (starke Treffer [bestell_id], schwache Treffer [bestell_id], Grund)"""
    uid_ = int(H["unternehmen"]())
    stark, grund = [], ""
    ids = [x for x in re.findall(r"<[^>]+>", " ".join([in_reply_to or "", referenzen or ""]))]
    if ids:
        for z in con.execute(f"SELECT DISTINCT bestellung_id FROM mail_nachrichten WHERE bestellung_id IS NOT NULL AND unternehmen_id=? AND message_id IN ({','.join('?'*len(ids))})", [uid_] + ids).fetchall():
            stark.append(z["bestellung_id"])
        if stark:
            grund = "Antwort in einem bekannten Mailverlauf"
    if not stark:
        nummern = set(NUMMER.findall((betreff or "") + " " + (text or "")[:5000]))
        for n in nummern:
            for z in con.execute("SELECT id FROM kb_bestellungen WHERE unternehmen_id=? AND upper(bestellnummer)=upper(?)", (uid_, n)).fetchall():
                stark.append(z["id"])
        if stark:
            grund = "Bestellnummer in der Nachricht"
    schwach = []
    if not stark:
        adr = _adressen(absender)
        for a in adr:
            for z in con.execute("SELECT id FROM kb_bestellungen WHERE unternehmen_id=? AND lower(kunde_email)=? AND storniert=0 ORDER BY id DESC LIMIT 10", (uid_, a)).fetchall():
                schwach.append(z["id"])
        if schwach:
            grund = "gleiche E-Mail-Adresse"
        else:
            name_teil = ""
            for n_, a in getaddresses([str(absender or "")]):
                name_teil = n_.strip()
            if len(name_teil) > 4:
                for z in con.execute("SELECT id FROM kb_bestellungen WHERE unternehmen_id=? AND lower(kunde_name)=lower(?) LIMIT 5", (uid_, name_teil)).fetchall():
                    schwach.append(z["id"])
                if schwach:
                    grund = "gleicher Name"
    return sorted(set(stark)), sorted(set(schwach)), grund


def nachricht_einlesen(roh, konto, bereich="auftrag", richtung="ein"):
    """Eine Roh-Nachricht speichern (einmalig) und zuordnen. -> (id, neu, zugeordnet_bestell_id oder None)"""
    msg = email.message_from_bytes(roh, policy=email.policy.default)
    mid = (msg.get("Message-ID") or "").strip() or "<roh-" + hashlib.sha256(roh).hexdigest()[:24] + "@lokal>"
    absender, empf, betreff = str(msg.get("From") or ""), str(msg.get("To") or ""), str(msg.get("Subject") or "")
    try:
        datum = parsedate_to_datetime(msg.get("Date")).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        datum = jetzt()
    text = _text_von(msg)
    con = _con()
    try:
        with dbk.transaktion(con):
            vorhanden = con.execute("SELECT id, bestellung_id FROM mail_nachrichten WHERE konto=? AND message_id=?", (konto, mid)).fetchone()
            if vorhanden:
                return vorhanden["id"], False, vorhanden["bestellung_id"]
            stark, schwach, grund = kandidaten(con, absender if richtung == "ein" else empf, betreff, text, msg.get("In-Reply-To"), msg.get("References"))
            bestellung, status, vorschlag = None, "offen", None
            if bereich != "auftrag":
                status = "buchhaltung"
            elif len(stark) == 1:
                bestellung, status = stark[0], "automatisch"
            elif len(stark) > 1:
                status, vorschlag = "mehrdeutig", stark
            elif schwach:
                status, vorschlag = ("vorschlag", schwach)
            cur = con.execute("""INSERT INTO mail_nachrichten (unternehmen_id, konto, message_id, in_reply_to, referenzen, richtung, bereich, absender, empfaenger,
                                 betreff, datum, text, bestellung_id, zuordnung_status, vorschlag, zuordnung_grund, importiert_am) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                              (int(H["unternehmen"]()), konto, mid, str(msg.get("In-Reply-To") or ""), str(msg.get("References") or ""), richtung, bereich,
                               absender[:300], empf[:300], betreff[:300], datum, text, bestellung, status,
                               json.dumps(vorschlag) if vorschlag else None, grund, jetzt()))
            nid = cur.lastrowid
            for teil in msg.iter_attachments():
                daten = teil.get_payload(decode=True) or b""
                name = _sauberer_name(teil.get_filename() or "anhang")
                if not daten or os.path.splitext(name.lower())[1] not in ERLAUBTE_ENDUNGEN or len(daten) > MAX_ANHANG:
                    continue
                did, _ = dokument_ablegen(bereich, daten, name, teil.get_content_type(), con=con)
                con.execute("INSERT INTO mail_anhaenge (nachricht_id, dokument_id, dateiname, typ, groesse) VALUES (?,?,?,?,?)",
                            (nid, did, name, teil.get_content_type(), len(daten)))
            return nid, True, bestellung
    finally:
        con.close()


def abrufen(postfach, konto, bereich="auftrag"):
    """Neue Nachrichten holen. -> (neue, doppelte). Doppelte (gleiche Message-ID) werden ignoriert."""
    neu = doppelt = 0
    for roh in postfach.abrufen("INBOX"):
        try:
            _, ist_neu, _ = nachricht_einlesen(roh, konto, bereich, "ein")
        except Exception as fehler:
            print("Mail konnte nicht gelesen werden:", type(fehler).__name__, flush=True)
            continue
        neu += ist_neu
        doppelt += (not ist_neu)
    # selbst oder extern (z. B. Apple Mail) beantwortete Nachrichten stehen im Gesendet-Ordner: ebenfalls importieren
    for roh in postfach.abrufen("Sent"):
        try:
            _, ist_neu, _ = nachricht_einlesen(roh, konto, bereich, "aus")
        except Exception:
            continue
        neu += ist_neu
        doppelt += (not ist_neu)
    return neu, doppelt


# ------------------------------------------------------------------ Zuordnung von Hand

def zuordnen(nachricht_id, bestellung_id, wer):
    con = _con()
    try:
        with dbk.transaktion(con):
            n = con.execute("SELECT id, bereich FROM mail_nachrichten WHERE id=? AND unternehmen_id=?", (nachricht_id, int(H["unternehmen"]()))).fetchone()
            b = con.execute("SELECT id FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bestellung_id, int(H["unternehmen"]()))).fetchone()
            if not n or not b or n["bereich"] != "auftrag":
                raise Fehler("Zuordnung nicht möglich.")
            con.execute("UPDATE mail_nachrichten SET bestellung_id=?, zuordnung_status='manuell', vorschlag=NULL WHERE id=?", (bestellung_id, nachricht_id))
    finally:
        con.close()


def ignorieren(nachricht_id):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE mail_nachrichten SET zuordnung_status='ignoriert' WHERE id=? AND bestellung_id IS NULL AND bereich='auftrag' AND unternehmen_id=?",
                        (nachricht_id, int(H["unternehmen"]())))
    finally:
        con.close()


def mails_zum_auftrag(bestell_id):
    con = _con()
    try:
        liste = []
        for z in con.execute("SELECT * FROM mail_nachrichten WHERE bestellung_id=? AND bereich='auftrag' AND unternehmen_id=? ORDER BY datum, id", (bestell_id, int(H["unternehmen"]()))).fetchall():
            d = dict(z)
            d["anhaenge"] = [dict(a) for a in con.execute("SELECT id, dateiname, typ, groesse FROM mail_anhaenge WHERE nachricht_id=?", (z["id"],)).fetchall()]
            liste.append(d)
        return liste
    finally:
        con.close()


def ungeklaerte_mails():
    con = _con()
    try:
        liste = []
        for z in con.execute("SELECT * FROM mail_nachrichten WHERE bereich='auftrag' AND bestellung_id IS NULL AND zuordnung_status!='ignoriert' AND unternehmen_id=? ORDER BY id DESC", (int(H["unternehmen"]()),)).fetchall():
            d = dict(z)
            d["vorschlag"] = json.loads(d["vorschlag"]) if d["vorschlag"] else []
            liste.append(d)
        return liste
    finally:
        con.close()


# ------------------------------------------------------------------ Antworten, Vorlagen

def vorlagen():
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT * FROM mail_vorlagen WHERE unternehmen_id=? ORDER BY name", (int(H["unternehmen"]()),)).fetchall()]
    finally:
        con.close()


def vorlage_speichern(vid, name, betreff, text):
    if not str(name or "").strip() or not str(text or "").strip():
        raise Fehler("Name und Text sind nötig.")
    con = _con()
    try:
        with dbk.transaktion(con):
            if vid:
                con.execute("UPDATE mail_vorlagen SET name=?, betreff=?, text=? WHERE id=? AND unternehmen_id=?", (name.strip(), betreff, text, vid, int(H["unternehmen"]())))
            else:
                con.execute("INSERT INTO mail_vorlagen (unternehmen_id, name, betreff, text) VALUES (?,?,?,?)", (int(H["unternehmen"]()), name.strip(), betreff, text))
    finally:
        con.close()


def vorlage_loeschen(vid):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("DELETE FROM mail_vorlagen WHERE id=? AND unternehmen_id=?", (vid, int(H["unternehmen"]())))
    finally:
        con.close()


def vorlage_fuellen(vorlage, auftrag):
    """Platzhalter {…} füllen; unbekannte bleiben leer. Nur Text, kein Code."""
    werte = {k: (auftrag.get(k) or "") for k in ("bestellnummer", "kunde_name", "abholdatum", "abholzeit", "standort", "rueckgabe")}
    def ersetze(t):
        return re.sub(r"\{(\w+)\}", lambda m: str(werte.get(m.group(1), "")), t or "")
    return ersetze(vorlage.get("betreff")), ersetze(vorlage.get("text"))


def ki_entwurf(auftrag, frage=""):
    """Vorbereitet, aber AUS: kein externer KI-Dienst, keine Kosten, keine Übertragung von Kundendaten.
    Liefert nur einen lokalen Textbaustein zur Prüfung; gesendet wird nie automatisch."""
    return ""


def antworten(postfach, konto, absender_adresse, bestell_id, betreff, text, wer):
    """Antwort aus dem Auftrag senden. Nur an die E-Mail-Adresse des Auftrags. Die Antwort steht danach im Verlauf und im Gesendet-Ordner.
    -> Meldung. Wirft ``Fehler``; nichts wird als gesendet gespeichert, wenn der Versand scheitert."""
    con = _con()
    try:
        a = con.execute("SELECT id, bestellnummer, kunde_email FROM kb_bestellungen WHERE id=? AND unternehmen_id=?", (bestell_id, int(H["unternehmen"]()))).fetchone()
        letzte = con.execute("SELECT message_id, referenzen FROM mail_nachrichten WHERE bestellung_id=? AND richtung='ein' AND bereich='auftrag' ORDER BY id DESC LIMIT 1", (bestell_id,)).fetchone()
    finally:
        con.close()
    if not a or not (a["kunde_email"] or "").strip():
        raise Fehler("Zu diesem Auftrag ist keine E-Mail-Adresse hinterlegt.")
    if not text.strip():
        raise Fehler("Bitte einen Text eingeben.")
    betreff = (betreff or "").strip() or f"Ihre Bestellung {a['bestellnummer']}"
    if a["bestellnummer"] not in betreff:
        betreff += f" [{a['bestellnummer']}]"
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = absender_adresse, a["kunde_email"].strip(), betreff.replace("\n", " ")
    m["Message-ID"] = make_msgid(domain=absender_adresse.split("@")[-1] or "lokal")
    m["Date"] = email.utils.formatdate(localtime=True)
    if letzte:
        m["In-Reply-To"] = letzte["message_id"]
        m["References"] = ((letzte["referenzen"] or "") + " " + letzte["message_id"]).strip()
    m.set_content(text)
    try:
        postfach.senden(m)
    except Exception as fehler:
        raise Fehler("Die E-Mail konnte nicht gesendet werden. Es wurde nichts verschickt. Bitte später noch einmal versuchen.") from fehler
    hinweis = ""
    if not postfach.smtp_legt_ab and not postfach.gesendet_enthaelt(m["Message-ID"]):
        try:
            postfach.in_gesendet_ablegen(m)
        except Exception:
            hinweis = " Hinweis: Die Kopie im Gesendet-Ordner konnte nicht angelegt werden."
    nachricht_einlesen(m.as_bytes(), konto, "auftrag", "aus")      # steht jetzt im Verlauf des Auftrags (gleiche Message-ID = nie doppelt)
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE mail_nachrichten SET bestellung_id=?, zuordnung_status='gesendet' WHERE konto=? AND message_id=?", (bestell_id, konto, m["Message-ID"]))
    finally:
        con.close()
    return "E-Mail gesendet." + hinweis
