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
import html
from html.parser import HTMLParser
import json
import os
import re
import threading
from datetime import datetime, timedelta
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
    con.execute("""CREATE TABLE IF NOT EXISTS mail_versand (
        id INTEGER PRIMARY KEY AUTOINCREMENT, unternehmen_id INTEGER NOT NULL DEFAULT 1, bestellung_id INTEGER NOT NULL,
        konto TEXT NOT NULL, message_id TEXT NOT NULL UNIQUE, empfaenger TEXT, betreff TEXT, pruefsumme TEXT, roh BLOB NOT NULL,
        status TEXT NOT NULL DEFAULT 'ausstehend', versuche INTEGER NOT NULL DEFAULT 0, versuch_am TEXT, smtp_am TEXT, fehler TEXT,
        archiv_status TEXT NOT NULL DEFAULT 'offen', archiv_fehler TEXT, eingelesen INTEGER NOT NULL DEFAULT 0,
        erstellt_am TEXT NOT NULL, erstellt_von TEXT, entschieden_von TEXT)""")
    con.execute("CREATE INDEX IF NOT EXISTS mail_versand_best ON mail_versand(bestellung_id)")
    con.execute("""CREATE TABLE IF NOT EXISTS mail_anhaenge (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nachricht_id INTEGER NOT NULL, dokument_id INTEGER NOT NULL, dateiname TEXT, typ TEXT, groesse INTEGER)""")
    # Welches Konto aus der Kontendatei wofür benutzt wird – je Unternehmen, ohne Zugangsdaten (die bleiben in der Datei)
    con.execute("""CREATE TABLE IF NOT EXISTS mail_zuordnung (
        unternehmen_id INTEGER NOT NULL, zweck TEXT NOT NULL, konto TEXT NOT NULL DEFAULT '',
        geaendert_am TEXT, geaendert_von TEXT, PRIMARY KEY (unternehmen_id, zweck))""")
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

class SendeFehlerSicher(Exception):
    """Der Mailserver hat die Nachricht nachweislich NICHT angenommen (Verbindung, Anmeldung, Empfänger oder Inhalt abgelehnt)."""

class Postfach:
    """Schnittstelle. ``abrufen`` liefert Roh-Nachrichten (bytes) mit Ordnername; ``senden`` verschickt; ``in_gesendet_ablegen`` legt eine Kopie ab."""
    smtp_legt_ab = False

    def abrufen(self, ordner="INBOX", seit=None):
        """``seit`` (Datum oder None): nur Nachrichten ab diesem Tag – None = alle."""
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
        """``sende_fehler``: True = sicher nichts angenommen; "unklar" = Server hat evtl. angenommen, Antwort ging verloren."""
        self.eingang, self.gesendet, self.ausgang = [], [], []
        self.smtp_legt_ab = smtp_legt_ab
        self.sende_fehler = sende_fehler
        self.ablegen_fehler = False

    def abrufen(self, ordner="INBOX", seit=None):
        return list(self.eingang if ordner == "INBOX" else self.gesendet)

    def senden(self, nachricht):
        if self.sende_fehler == "unklar":
            self.ausgang.append(nachricht)           # angekommen, aber die Bestätigung ging verloren
            raise OSError("Verbindung nach dem Senden abgebrochen (Test)")
        if self.sende_fehler:
            raise SendeFehlerSicher("Versand gestört (Test)")
        self.ausgang.append(nachricht)
        if self.smtp_legt_ab:
            self.gesendet.append(nachricht.as_bytes())

    def in_gesendet_ablegen(self, nachricht):
        if self.ablegen_fehler:
            raise OSError("Ablage gestört (Test)")
        self.gesendet.append(nachricht.as_bytes())

    def gesendet_enthaelt(self, message_id):
        return any(message_id.encode() in raw for raw in self.gesendet)


class ImapSmtpPostfach(Postfach):
    """Echter Anschluss (STRATO). NICHT praktisch geprüft. Nutzt ausschließlich verschlüsselte Verbindungen (SSL/TLS)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.smtp_legt_ab = bool(cfg.get("smtp_legt_ab", False))

    def abrufen(self, ordner="INBOX", seit=None):
        import imaplib
        c = self.cfg
        if ordner == "Sent":          # der Gesendet-Ordner heißt je Anbieter anders (STRATO z. B. „Gesendete Objekte“)
            ordner = c.get("gesendet_ordner", "Sent")
        m = imaplib.IMAP4_SSL(c["imap_host"], int(c.get("imap_port", 993)), timeout=60)
        try:
            m.login(c["benutzer"], c["passwort"])
            status, _ = m.select(_imap_ordnername(ordner), readonly=True)
            if status != "OK":
                raise Fehler(f"Den Mailordner „{ordner}“ gibt es im Postfach nicht (Einstellung gesendet_ordner prüfen).")
            if seit:
                monat = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")[seit.month - 1]
                _, daten = m.search(None, "SINCE", f"{seit.day:02d}-{monat}-{seit.year}")
            else:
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
        try:                      # bis hierher ist nichts übertragen: jeder Fehler ist ein sicherer Fehlschlag
            s = smtplib.SMTP_SSL(c["smtp_host"], int(c.get("smtp_port", 465)), timeout=30)
            s.login(c["benutzer"], c["passwort"])
        except Exception as fehler:
            raise SendeFehlerSicher(str(fehler)) from fehler
        try:
            s.send_message(nachricht)
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError, smtplib.SMTPHeloError) as fehler:
            raise SendeFehlerSicher(str(fehler)) from fehler
        finally:                  # jeder andere Fehler (Abbruch, Zeitüberschreitung) bleibt ein unklarer Ausgang
            try:
                s.quit()
            except Exception:
                pass

    def in_gesendet_ablegen(self, nachricht):
        import imaplib, time
        c = self.cfg
        m = imaplib.IMAP4_SSL(c["imap_host"], int(c.get("imap_port", 993)))
        try:
            m.login(c["benutzer"], c["passwort"])
            m.append(_imap_ordnername(c.get("gesendet_ordner", "Sent")), "\\Seen", imaplib.Time2Internaldate(time.time()), nachricht.as_bytes())
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def gesendet_enthaelt(self, message_id):
        return any(message_id.encode() in raw for raw in self.abrufen(self.cfg.get("gesendet_ordner", "Sent")))


def _imap_ordnername(name):
    """Ordnernamen mit Leerzeichen (z. B. „Gesendete Objekte“) müssen für IMAP in Anführungszeichen stehen."""
    name = str(name)
    return f'"{name}"' if (" " in name and not name.startswith('"')) else name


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


# Unsichtbare Füllzeichen, mit denen Newsletter ihre Vorschauzeile auffüllen (erscheinen sonst als „kryptische Zeichen“)
_UNSICHTBAR = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0]")


def lesbar(text):
    """Text einer Mail für die Anzeige: HTML-Zeichencodes (&nbsp; …) aufgelöst, unsichtbare Füllzeichen entfernt, Leerraum gestrafft.
    Wirkt auch auf früher gespeicherte Texte; ändert nichts in der Datenbank."""
    t = html.unescape(str(text or "")) if "&" in str(text or "") else str(text or "")
    t = _UNSICHTBAR.sub("", t).replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


class _HtmlText(HTMLParser):
    """HTML → reiner Text: Stil-, Skript- und Kopfbereiche fallen weg, Absätze werden Zeilenumbrüche, Links behalten ihr Ziel nicht."""
    UNSICHTBARE_BEREICHE = {"style", "script", "head", "title", "noscript", "template"}
    ABSATZ = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "hr", "section", "article"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.teile, self.tiefe = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.UNSICHTBARE_BEREICHE:
            self.tiefe += 1
        elif tag in self.ABSATZ:
            self.teile.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in self.ABSATZ:
            self.teile.append("\n")

    def handle_endtag(self, tag):
        if tag in self.UNSICHTBARE_BEREICHE:
            self.tiefe = max(0, self.tiefe - 1)
        elif tag in self.ABSATZ:
            self.teile.append("\n")

    def handle_data(self, daten):
        if not self.tiefe:
            self.teile.append(daten)


def html_zu_text(quelle):
    p = _HtmlText()
    try:
        p.feed(str(quelle or ""))
        p.close()
    except Exception:
        return lesbar(re.sub(r"<[^>]+>", " ", str(quelle or "")))
    return lesbar("".join(p.teile))


def _text_von(msg):
    teil = msg.get_body(preferencelist=("plain",))
    if teil is not None:
        try:
            return lesbar(teil.get_content())[:50000]
        except Exception:
            return ""
    teil = msg.get_body(preferencelist=("html",))
    if teil is not None:
        try:
            return html_zu_text(teil.get_content())[:50000]       # nur Text; nie als HTML ausgeliefert
        except Exception:
            return ""
    return ""


# Newsletter, Werbung und automatische Mails: keine Kundenmails, werden beim Einlesen aussortiert (nicht gelöscht, zurückholbar)
_AUTOMATISCHE_ABSENDER = re.compile(r"^(no-?reply|do-?not-?reply|noreply-[^@]*|mailer-daemon|postmaster|newsletter|news|marketing|notifications?|benachrichtigung(en)?)@", re.I)


def automatische_mail(msg, absender):
    """-> Grund (Text) oder "" – nur eindeutige Kennzeichen, damit keine Kundenmail aussortiert wird."""
    if msg.get("List-Unsubscribe") or msg.get("List-Id"):
        return "Newsletter (Abmeldelink)"
    if str(msg.get("Precedence") or "").strip().lower() in ("bulk", "list", "junk"):
        return "Massenversand"
    auto = str(msg.get("Auto-Submitted") or "").strip().lower()
    if auto and auto != "no":
        return "automatische Mail"
    for a in _adressen(absender):
        if _AUTOMATISCHE_ABSENDER.match(a):
            return "automatischer Absender"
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
            elif richtung == "ein" and automatische_mail(msg, absender):
                status, grund = "aussortiert", automatische_mail(msg, absender) + " – automatisch aussortiert"
            cur = con.execute("""INSERT INTO mail_nachrichten (unternehmen_id, konto, message_id, in_reply_to, referenzen, richtung, bereich, absender, empfaenger,
                                 betreff, datum, text, bestellung_id, zuordnung_status, vorschlag, zuordnung_grund, importiert_am) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                              (int(H["unternehmen"]()), konto, mid, str(msg.get("In-Reply-To") or ""), str(msg.get("References") or ""), richtung, bereich,
                               absender[:300], empf[:300], betreff[:300], datum, text, bestellung, status,
                               json.dumps(vorschlag) if vorschlag else None, grund, jetzt()))
            nid = cur.lastrowid
            for teil in msg.iter_attachments():
                daten = teil.get_payload(decode=True) or b""
                name = _sauberer_name(teil.get_filename() or "anhang")
                endung = os.path.splitext(name.lower())[1]
                if not daten or (endung not in ERLAUBTE_ENDUNGEN and not (bereich == "buchhaltung" and endung == ".xml")) or len(daten) > MAX_ANHANG:
                    continue
                did, _ = dokument_ablegen(bereich, daten, name, teil.get_content_type(), con=con)
                con.execute("INSERT INTO mail_anhaenge (nachricht_id, dokument_id, dateiname, typ, groesse) VALUES (?,?,?,?,?)",
                            (nid, did, name, teil.get_content_type(), len(daten)))
            return nid, True, bestellung
    finally:
        con.close()


def abrufen(postfach, konto, bereich="auftrag", seit=None):
    """Neue Nachrichten holen. -> (neue, doppelte). Doppelte (gleiche Message-ID) werden ignoriert.
    ``seit``: nur Nachrichten ab diesem Tag ansehen (automatischer Abruf); None = das ganze Postfach."""
    neu = doppelt = 0
    for roh in postfach.abrufen("INBOX", seit):
        try:
            _, ist_neu, _ = nachricht_einlesen(roh, konto, bereich, "ein")
        except Exception as fehler:
            print("Mail konnte nicht gelesen werden:", type(fehler).__name__, flush=True)
            continue
        neu += ist_neu
        doppelt += (not ist_neu)
    # selbst oder extern (z. B. Apple Mail) beantwortete Nachrichten stehen im Gesendet-Ordner: ebenfalls importieren
    for roh in postfach.abrufen("Sent", seit):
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


OFFEN_BEDINGUNG = "bereich='auftrag' AND richtung='ein' AND bestellung_id IS NULL AND zuordnung_status NOT IN ('ignoriert','aussortiert')"


def ungeklaerte_mails(grenze=None):
    """Eingegangene Mails ohne Auftrag, die noch jemand ansehen muss (neueste zuerst). Gesendete Mails und Aussortiertes zählen nicht."""
    con = _con()
    try:
        liste = []
        sql = f"SELECT * FROM mail_nachrichten WHERE {OFFEN_BEDINGUNG} AND unternehmen_id=? ORDER BY datum DESC, id DESC" + (" LIMIT ?" if grenze else "")
        for z in con.execute(sql, (int(H["unternehmen"]()),) + ((int(grenze),) if grenze else ())).fetchall():
            d = dict(z)
            d["vorschlag"] = json.loads(d["vorschlag"]) if d["vorschlag"] else []
            liste.append(d)
        return liste
    finally:
        con.close()


def ungeklaerte_anzahl():
    con = _con()
    try:
        return con.execute(f"SELECT COUNT(*) FROM mail_nachrichten WHERE {OFFEN_BEDINGUNG} AND unternehmen_id=?", (int(H["unternehmen"]()),)).fetchone()[0]
    finally:
        con.close()


def ungeklaert_stand(con, unternehmen_id):
    """Für Aufgabe und Benachrichtigung: (Anzahl, Datum der neuesten, Kennung). Die Kennung wächst nur, wenn eine NEUE Mail
    Aufmerksamkeit braucht – Zuordnen oder „Kein Kundenauftrag“ ändern sie nicht, also kommt dadurch keine neue Meldung."""
    n, datum = con.execute(f"SELECT COUNT(*), MAX(datum) FROM mail_nachrichten WHERE {OFFEN_BEDINGUNG} AND unternehmen_id=?", (unternehmen_id,)).fetchone()
    if not n:
        return 0, "", ""
    hoch = con.execute("SELECT MAX(id) FROM mail_nachrichten WHERE bereich='auftrag' AND richtung='ein' AND unternehmen_id=? "
                       "AND zuordnung_status NOT IN ('automatisch','aussortiert','buchhaltung','gesendet')", (unternehmen_id,)).fetchone()[0]
    return n, datum or "", str(hoch or 0)


def aussortierte_mails(grenze=200):
    """Als „Kein Kundenauftrag“ markierte oder automatisch aussortierte Eingänge (neueste zuerst) – zum Zurückholen."""
    con = _con()
    try:
        return [dict(z) for z in con.execute("SELECT id, absender, betreff, datum, zuordnung_status, zuordnung_grund FROM mail_nachrichten WHERE bereich='auftrag' "
                                             "AND richtung='ein' AND bestellung_id IS NULL AND zuordnung_status IN ('ignoriert','aussortiert') AND unternehmen_id=? "
                                             "ORDER BY datum DESC, id DESC LIMIT ?", (int(H["unternehmen"]()), int(grenze))).fetchall()]
    finally:
        con.close()


def aussortiert_anzahl():
    con = _con()
    try:
        return con.execute("SELECT COUNT(*) FROM mail_nachrichten WHERE bereich='auftrag' AND richtung='ein' AND bestellung_id IS NULL "
                           "AND zuordnung_status IN ('ignoriert','aussortiert') AND unternehmen_id=?", (int(H["unternehmen"]()),)).fetchone()[0]
    finally:
        con.close()


def zurueckholen(nachricht_id):
    """Eine aussortierte oder als „Kein Kundenauftrag“ markierte Mail wieder in die offene Liste."""
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE mail_nachrichten SET zuordnung_status='offen' WHERE id=? AND bestellung_id IS NULL AND bereich='auftrag' "
                        "AND zuordnung_status IN ('ignoriert','aussortiert') AND unternehmen_id=?", (nachricht_id, int(H["unternehmen"]())))
    finally:
        con.close()


def alle_ignorieren(bis_datum, wer=""):
    """Alle offenen Eingänge, die vor oder an ``bis_datum`` (JJJJ-MM-TT) eingegangen sind, als „Kein Kundenauftrag“ markieren.
    Nichts wird gelöscht; jede Mail lässt sich einzeln zurückholen. -> Anzahl"""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(bis_datum or "")):
        raise Fehler("Bitte ein Datum angeben.")
    con = _con()
    try:
        with dbk.transaktion(con):
            cur = con.execute(f"UPDATE mail_nachrichten SET zuordnung_status='ignoriert', zuordnung_grund=? WHERE {OFFEN_BEDINGUNG} AND unternehmen_id=? AND substr(datum,1,10)<=?",
                              (f"gesammelt als „Kein Kundenauftrag“ markiert{(' von ' + str(wer)[:80]) if wer else ''}", int(H["unternehmen"]()), bis_datum))
            return cur.rowcount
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


VERSAND_TEXTE = {
    "ausstehend": "Versand ausstehend",
    "sendet": "Wird gerade gesendet",
    "fehlgeschlagen": "Versand fehlgeschlagen (nichts verschickt)",
    "unklar": "Versandstatus unklar – bitte prüfen, nicht noch einmal senden",
    "gesendet": "Versand erfolgreich",
}
UNKLAR_NACH_SEKUNDEN = 120      # „wird gesendet“ länger als das gilt als unklar (Programm wurde unterbrochen)


def _jetzt_s():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _wirksamer_status(z):
    if z["status"] == "sendet":
        try:
            if (datetime.now() - datetime.strptime(z["versuch_am"], "%Y-%m-%d %H:%M:%S")).total_seconds() > UNKLAR_NACH_SEKUNDEN:
                return "unklar"
        except (TypeError, ValueError):
            return "unklar"
    return z["status"]


def antworten(postfach, konto, absender_adresse, bestell_id, betreff, text, wer):
    """Antwort aus dem Auftrag senden. Nur an die E-Mail-Adresse des Auftrags.

    Ablauf, der ein doppeltes Senden ausschließt: (1) die vollständige Nachricht wird MIT fester Message-ID gespeichert, (2) erst dann
    wird gesendet, (3) das Ergebnis wird festgehalten, (4) Ablage im Gesendet-Ordner und Verlauf im Auftrag werden - wenn nötig später -
    nachgeholt, ohne je neu zu senden. Bei unklarem Ausgang wird nie automatisch noch einmal gesendet. -> Meldung. Wirft ``Fehler``."""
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
    summe = hashlib.sha256(f"{bestell_id}|{m['To']}|{m['Subject']}|{text.strip()}".encode()).hexdigest()
    u = int(H["unternehmen"]())
    con = _con()
    try:
        with dbk.transaktion(con):
            offen = con.execute("SELECT id, status, versuch_am FROM mail_versand WHERE bestellung_id=? AND unternehmen_id=? AND status IN ('sendet','unklar')", (bestell_id, u)).fetchall()
            if offen:
                raise Fehler("Zu diesem Auftrag gibt es einen Versand mit unklarem Ausgang. Bitte zuerst dort prüfen (Gesendet-Ordner), nicht noch einmal senden.")
            doppelt = con.execute("SELECT 1 FROM mail_versand WHERE bestellung_id=? AND pruefsumme=? AND status='gesendet' AND erstellt_am>=?",
                                  (bestell_id, summe, (datetime.now().replace(microsecond=0) - __import__('datetime').timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S"))).fetchone()
            if doppelt:
                raise Fehler("Genau diese Nachricht wurde vor kurzem schon gesendet. Sie wurde nicht noch einmal verschickt.")
            vid = con.execute("INSERT INTO mail_versand (unternehmen_id, bestellung_id, konto, message_id, empfaenger, betreff, pruefsumme, roh, erstellt_am, erstellt_von) VALUES (?,?,?,?,?,?,?,?,?,?)",
                              (u, bestell_id, konto, m["Message-ID"], m["To"], betreff[:300], summe, m.as_bytes(), _jetzt_s(), wer)).lastrowid
    finally:
        con.close()
    return _versenden(postfach, konto, vid, wer)


def _versenden(postfach, konto, vid, wer=""):
    con = _con()
    try:
        with dbk.transaktion(con):
            n = con.execute("UPDATE mail_versand SET status='sendet', versuche=versuche+1, versuch_am=?, fehler=NULL WHERE id=? AND status IN ('ausstehend','fehlgeschlagen') AND unternehmen_id=?",
                            (_jetzt_s(), vid, int(H["unternehmen"]()))).rowcount
        if n != 1:
            raise Fehler("Diese Nachricht wird gerade gesendet oder wurde schon gesendet. Es wurde nichts doppelt verschickt.")
        z = con.execute("SELECT roh FROM mail_versand WHERE id=?", (vid,)).fetchone()
        nachricht = email.message_from_bytes(z["roh"], policy=email.policy.default)
    finally:
        con.close()
    try:
        postfach.senden(nachricht)
    except SendeFehlerSicher as f:
        _setze(vid, status="fehlgeschlagen", fehler=str(f)[:300])
        raise Fehler("Die E-Mail konnte nicht gesendet werden. Es wurde nichts verschickt. Sie können es später erneut versuchen.") from f
    except Exception as f:
        _setze(vid, status="unklar", fehler=str(f)[:300])
        raise Fehler("Der Versand wurde unterbrochen, ob die E-Mail beim Empfänger ankommt, ist UNKLAR. Bitte NICHT noch einmal senden, sondern unter „Versand prüfen“ nachsehen.") from f
    for _ in range(3):             # das Ergebnis muss festgehalten werden; sonst bleibt „sendet“ stehen und gilt später als unklar
        try:
            _setze(vid, status="gesendet", smtp_am=_jetzt_s())
            break
        except Exception:
            continue
    hinweise = nachbereiten(postfach, vid)
    return "E-Mail gesendet." + ("".join(" " + h for h in hinweise))


def _setze(vid, **felder):
    con = _con()
    try:
        with dbk.transaktion(con):
            con.execute("UPDATE mail_versand SET " + ", ".join(f"{k}=?" for k in felder) + " WHERE id=?", list(felder.values()) + [vid])
    finally:
        con.close()


def nachbereiten(postfach, vid):
    """Nach angenommenem Versand: Kopie im Gesendet-Ordner und Eintrag im Auftrag. Wiederholbar, sendet NIE neu. -> Liste von Hinweisen."""
    hinweise = []
    con = _con()
    try:
        z = con.execute("SELECT * FROM mail_versand WHERE id=?", (vid,)).fetchone()
    finally:
        con.close()
    if not z or z["status"] != "gesendet":
        return hinweise
    nachricht = email.message_from_bytes(z["roh"], policy=email.policy.default)
    if z["archiv_status"] != "erledigt":
        try:
            if postfach.smtp_legt_ab or postfach.gesendet_enthaelt(z["message_id"]):
                _setze(vid, archiv_status="erledigt", archiv_fehler=None)
            else:
                postfach.in_gesendet_ablegen(nachricht)
                _setze(vid, archiv_status="erledigt", archiv_fehler=None)
        except Exception as f:
            _setze(vid, archiv_status="ausstehend", archiv_fehler=str(f)[:300])
            hinweise.append("Hinweis: Die Kopie im Gesendet-Ordner fehlt noch und wird nachgeholt (die E-Mail selbst ist verschickt).")
    if not z["eingelesen"]:
        try:
            nachricht_einlesen(z["roh"], z["konto"], "auftrag", "aus")
            con = _con()
            try:
                with dbk.transaktion(con):
                    con.execute("UPDATE mail_nachrichten SET bestellung_id=?, zuordnung_status='gesendet' WHERE konto=? AND message_id=?", (z["bestellung_id"], z["konto"], z["message_id"]))
                    con.execute("UPDATE mail_versand SET eingelesen=1 WHERE id=?", (vid,))
            finally:
                con.close()
        except Exception as f:
            hinweise.append("Hinweis: Der Eintrag im Auftragsverlauf fehlt noch und wird nachgeholt (die E-Mail selbst ist verschickt).")
    return hinweise


def versand_pruefen(postfach, vid):
    """Unklaren Versand klären: Steht die Nachricht im Gesendet-Ordner, gilt sie als gesendet. Sonst bleibt der Stand unklar. -> Meldung."""
    con = _con()
    try:
        z = con.execute("SELECT * FROM mail_versand WHERE id=? AND unternehmen_id=?", (vid, int(H["unternehmen"]()))).fetchone()
    finally:
        con.close()
    if not z:
        raise Fehler("Diesen Versand gibt es nicht.")
    if _wirksamer_status(z) != "unklar":
        return "Der Stand ist nicht unklar: " + VERSAND_TEXTE.get(z["status"], z["status"]) + "."
    try:
        gefunden = postfach.gesendet_enthaelt(z["message_id"])
    except Exception as f:
        raise Fehler("Der Gesendet-Ordner konnte nicht gelesen werden. Stand bleibt unklar.") from f
    if gefunden:
        _setze(vid, status="gesendet", smtp_am=z["smtp_am"] or _jetzt_s())
        nachbereiten(postfach, vid)
        return "Gefunden: Die E-Mail wurde verschickt. Der Stand ist jetzt „erfolgreich“."
    return "Nicht im Gesendet-Ordner gefunden. Das beweist nicht, dass nichts verschickt wurde. Bitte im Postfach nachsehen und dann hier entscheiden."


def versand_entscheiden(vid, entscheidung, wer):
    """Verwaltung entscheidet bei unklarem Stand ausdrücklich: ``gesendet`` (ist angekommen) oder ``nicht_gesendet`` (erneutes Senden erlaubt)."""
    con = _con()
    try:
        with dbk.transaktion(con):
            z = con.execute("SELECT status, versuch_am FROM mail_versand WHERE id=? AND unternehmen_id=?", (vid, int(H["unternehmen"]()))).fetchone()
            if not z or _wirksamer_status(z) != "unklar":
                raise Fehler("Dieser Versand ist nicht unklar.")
            if entscheidung == "gesendet":
                con.execute("UPDATE mail_versand SET status='gesendet', smtp_am=COALESCE(smtp_am,?), entschieden_von=? WHERE id=?", (_jetzt_s(), wer, vid))
            elif entscheidung == "nicht_gesendet":
                con.execute("UPDATE mail_versand SET status='fehlgeschlagen', entschieden_von=? WHERE id=?", (wer, vid))
            else:
                raise Fehler("Unbekannte Entscheidung.")
    finally:
        con.close()
    return "Gespeichert."


def versand_wiederholen(postfach, konto, vid, wer):
    """Nur für „fehlgeschlagen“ oder „ausstehend“: dieselbe Nachricht (gleiche Message-ID) noch einmal senden."""
    return _versenden(postfach, konto, vid, wer)


def nacharbeit(postfach):
    """Holt Fehlendes nach (Gesendet-Ordner, Verlauf) und klärt unklare Fälle, wenn möglich. Sendet nie neu. -> Anzahl bearbeiteter Einträge."""
    con = _con()
    try:
        zeilen = con.execute("SELECT id, status, versuch_am FROM mail_versand WHERE unternehmen_id=? AND (status IN ('sendet','unklar') OR (status='gesendet' AND (archiv_status!='erledigt' OR eingelesen=0)))",
                             (int(H["unternehmen"]()),)).fetchall()
    finally:
        con.close()
    n = 0
    for z in zeilen:
        try:
            if z["status"] in ("sendet", "unklar"):
                if _wirksamer_status(z) == "unklar":
                    versand_pruefen(postfach, z["id"])
            else:
                nachbereiten(postfach, z["id"])
            n += 1
        except Exception:
            pass
    return n


def versandliste(bestell_id=None, nur_offene=False):
    con = _con()
    try:
        sql = "SELECT id, bestellung_id, empfaenger, betreff, status, versuche, versuch_am, smtp_am, fehler, archiv_status, archiv_fehler, eingelesen, erstellt_am, erstellt_von, message_id FROM mail_versand WHERE unternehmen_id=?"
        par = [int(H["unternehmen"]())]
        if bestell_id:
            sql += " AND bestellung_id=?"
            par.append(bestell_id)
        liste = []
        for z in con.execute(sql + " ORDER BY id DESC", par).fetchall():
            d = dict(z)
            d["wirksam"] = _wirksamer_status(z)
            d["text"] = VERSAND_TEXTE.get(d["wirksam"], d["wirksam"])
            d["nacharbeit"] = d["status"] == "gesendet" and (d["archiv_status"] != "erledigt" or not d["eingelesen"])
            d["offen"] = d["wirksam"] != "gesendet" or d["nacharbeit"]
            if nur_offene and not d["offen"]:
                continue
            liste.append(d)
        return liste
    finally:
        con.close()


# ------------------------------------------------------------------ Welches Konto wofür (Einstellungsseite „Mailkonten“)

# Eingehend: aus welchem Postfach geholt wird
EINGANG = (
    ("kunden_abruf", "Kundenmails", "landen in der Auftragsakte · alle 15 Minuten"),
    ("rechnungen_abruf", "Lieferantenrechnungen", "landen unter Lieferantenrechnungen · alle 15 Minuten"),
)
# Ausgehend: jede Mail, die das Programm verschickt – (Zweck, Titel, wann sie kommt, Empfänger fest oder None = einstellbar)
AUSGANG = (
    ("kunden_senden", "Kundenkommunikation", "Antworten aus der Auftragsakte", "Kundin / Kunde des Auftrags"),
    ("tagesmail", "Tageszusammenfassung Bestellungen", "täglich 6 Uhr, Bestellungen vom Vortag (auch die Test-Mail)", None),
    ("zeiten_export", "Zeiterfassung Monats-Export", "am Monatsanfang", None),
    ("bh_erinnerung", "Monatserinnerung Buchhaltung", "am 3. jedes Monats", None),
    ("beleg_anfordern", "Beleg anfordern", "wenn Sie einen fehlenden Beleg anfordern", "Adresse, die Sie beim Anfordern eintragen"),
)
ZWECKE = EINGANG + tuple((z[0], z[1], z[2]) for z in AUSGANG)
ZWECK_NAMEN = {z[0]: z[1] for z in ZWECKE}
ABRUF_ZWECKE = ("kunden_abruf", "rechnungen_abruf")
# Nur diese drei benutzten früher das erste Konto der Datei; alle übrigen Mails gingen über den Server-Versand (mail.env)
ALTE_ZWECKE = ("kunden_abruf", "kunden_senden", "rechnungen_abruf")
SERVER_VERSAND = ("tagesmail", "zeiten_export", "bh_erinnerung", "beleg_anfordern")


def konten_uebersicht():
    """Konten aus der Datei ohne Zugangsdaten: [(name, adresse)]. Fehler beim Lesen -> leere Liste + Meldung."""
    try:
        konten = konten_laden()
    except (Fehler, ValueError, OSError) as fehler:
        return [], str(fehler)
    return [(n, str((c or {}).get("absender") or (c or {}).get("benutzer") or "")) for n, c in konten.items()], ""


def zuordnung(uid):
    """{zweck: konto} wie gespeichert ('' = nicht benutzt); leeres dict = noch nie gespeichert (bisheriges Verhalten)."""
    con = _con()
    try:
        return {z["zweck"]: z["konto"] for z in con.execute("SELECT zweck, konto FROM mail_zuordnung WHERE unternehmen_id=?", (int(uid),))}
    finally:
        con.close()


def konto_fuer(zweck, uid):
    """Name des Kontos für diesen Zweck oder None (bei Server-Mails: None = Server-Versand über mail.env).
    Noch nichts gespeichert: wie bisher – Kundenmails und Rechnungen über das erste Konto der Datei, alles andere über den Server-Versand."""
    konten = konten_laden()
    if not konten:
        return None
    z = zuordnung(uid)
    if not z:
        return next(iter(konten)) if zweck in ALTE_ZWECKE else None
    name = z.get(zweck) or ""
    return name if name in konten else None


def zuordnung_speichern(uid, werte, wer):
    """``werte``: {zweck: kontoname oder ''}. Prüft: Konto existiert, ein Postfach wird nicht für zwei Abrufzwecke
    und nicht von zwei Unternehmen abgerufen (sonst landen Mails im falschen Bereich bzw. Unternehmen). -> Meldungstext"""
    uid = int(uid)
    konten = konten_laden()
    neu = {}
    for zweck, _, _ in ZWECKE:
        name = str(werte.get(zweck) or "").strip()
        if name and name not in konten:
            raise Fehler(f"Das Konto „{name}“ steht nicht in der Kontendatei.")
        neu[zweck] = name
    if neu["kunden_abruf"] and neu["kunden_abruf"] == neu["rechnungen_abruf"]:
        raise Fehler("Kundenmails und Lieferantenrechnungen können nicht aus demselben Postfach abgeholt werden – "
                     "jede Mail landet nur an einer Stelle. Bitte für Rechnungen ein eigenes Postfach wählen oder „nicht benutzen“.")
    con = _con()
    try:
        with dbk.transaktion(con):
            for zweck in ABRUF_ZWECKE:
                if not neu[zweck]:
                    continue
                fremd = con.execute("SELECT unternehmen_id FROM mail_zuordnung WHERE unternehmen_id<>? AND konto=? AND zweck IN (?,?)",
                                    (uid, neu[zweck]) + ABRUF_ZWECKE).fetchone()
                if fremd:
                    raise Fehler(f"Das Postfach „{neu[zweck]}“ wird schon von einem anderen Unternehmen abgerufen.")
            vorher = {z["zweck"]: z["konto"] for z in con.execute("SELECT zweck, konto FROM mail_zuordnung WHERE unternehmen_id=?", (uid,))}
            for zweck, name in neu.items():
                con.execute("""INSERT INTO mail_zuordnung (unternehmen_id, zweck, konto, geaendert_am, geaendert_von) VALUES (?,?,?,?,?)
                               ON CONFLICT(unternehmen_id, zweck) DO UPDATE SET konto=excluded.konto, geaendert_am=excluded.geaendert_am,
                               geaendert_von=excluded.geaendert_von""", (uid, zweck, name, jetzt(), str(wer or "")[:100]))
    finally:
        con.close()
    if H.get("protokoll"):
        H["protokoll"](wer, "mailkonten", "zuordnung", "Mailkonten zugeordnet",
                       json.dumps(vorher, ensure_ascii=False), json.dumps(neu, ensure_ascii=False), uid)
    return "Gespeichert. Die Zuordnung gilt ab sofort, auch für den automatischen Abruf."


def versandkonto(zweck, uid=None):
    """Zugangsdaten des gewählten Kontos für eine Server-Mail (Tagesmail, Export …) oder None = Server-Versand (mail.env)."""
    try:
        konten = konten_laden()
    except Fehler:
        return None
    name = konto_fuer(zweck, H["unternehmen"]() if uid is None else uid) if konten else None
    cfg = konten.get(name) if name else None
    return cfg if (cfg and cfg.get("smtp_host") and cfg.get("benutzer") and cfg.get("passwort")) else None


def postfach_fuer(zweck, uid=None):
    """Echtes Postfach für einen Zweck -> (postfach, kontoname, absenderadresse). Im Testbetrieb wird nie verbunden."""
    if os.environ.get("TEST_MODUS") == "1":
        raise Fehler("Im Testbetrieb werden keine echten E-Mails abgerufen oder gesendet.")
    konten = konten_laden()
    if not konten:
        raise Fehler("Es sind noch keine Mail-Zugangsdaten auf dem Server hinterlegt (siehe docs/ZUGANGSDATEN.md, Z4).")
    name = konto_fuer(zweck, H["unternehmen"]() if uid is None else uid)
    if not name:
        raise Fehler(f"Für „{ZWECK_NAMEN.get(zweck, zweck)}“ ist kein Mailkonto ausgewählt (Einstellungen → Mailkonten).")
    cfg = konten[name]
    return ImapSmtpPostfach(cfg), name, cfg.get("absender") or cfg["benutzer"]


def abruf_auftraege():
    """Was der automatische Abruf holt: [(unternehmen_id oder None, zweck, konto)].
    Gespeicherte Zuordnungen gelten; ein Unternehmen ohne gespeicherte Zuordnung (bisheriges Verhalten) holt nur Kundenmails
    aus dem ersten Konto – Unternehmen aus der Kontendatei (``unternehmen_id``), sonst das Stammunternehmen –, sofern dieses
    Postfach nicht schon ausdrücklich zugeordnet ist."""
    konten = konten_laden()
    if not konten:
        return []
    con = _con()
    try:
        zeilen = con.execute("SELECT unternehmen_id, zweck, konto FROM mail_zuordnung WHERE zweck IN (?,?) AND konto<>'' ORDER BY unternehmen_id, zweck",
                             ABRUF_ZWECKE).fetchall()
        gespeichert = {z[0] for z in con.execute("SELECT DISTINCT unternehmen_id FROM mail_zuordnung")}
    finally:
        con.close()
    auftraege = [(z["unternehmen_id"], z["zweck"], z["konto"]) for z in zeilen if z["konto"] in konten]
    erstes = next(iter(konten))
    alt_uid = (konten.get(erstes) or {}).get("unternehmen_id")
    if int(alt_uid or 1) not in gespeichert and not any(a[2] == erstes for a in auftraege):
        auftraege.insert(0, (alt_uid, "kunden_abruf", erstes))
    return auftraege


# ------------------------------------------------------------------ Automatischer Abruf

AUTOMATIK = {"minuten": 0, "letzter_lauf": "", "meldung": "noch nicht gelaufen", "fehler": False}
_automatik = {"thread": None}
_abruf_sperre = threading.Lock()


ERSTLAUF_TAGE = 7          # automatischer Abruf nach dem Programmstart
HAND_ABRUF_TAGE = 30       # Knopf „Postfach jetzt abrufen“


def hand_abruf_seit():
    return (datetime.now() - timedelta(days=HAND_ABRUF_TAGE)).date()


def automatik_minuten():
    """Abstand in Minuten aus OP_MAIL_ABRUF_MINUTEN (Standard 15, mindestens 5; 0 = automatischer Abruf aus)."""
    wert = os.environ.get("OP_MAIL_ABRUF_MINUTEN", "15").strip()
    try:
        minuten = int(wert)
    except ValueError:
        minuten = 15
    return 0 if minuten <= 0 else max(5, minuten)


def automatik_lauf(postfach_fabrik=None, unternehmen_setzen=None, voll=False, rechnungen_nachlauf=None):
    """Ein Durchgang über alle zugeordneten Postfächer (wie die Knöpfe „Postfach jetzt abrufen“). Sendet nie etwas.
    ``postfach_fabrik(zweck)`` -> (postfach, konto, absender) für das gerade gesetzte Unternehmen (Standard: ``postfach_fuer``).
    ``voll``: erster Lauf nach dem Start – die letzten ERSTLAUF_TAGE Tage (nie das ganze Postfach, sonst kommen alte Mails,
    Newsletter und Werbung in die Liste „ohne Zuordnung“), sonst nur die letzten drei Tage.
    ``rechnungen_nachlauf(uid)``: erkennt Rechnungen in neu geholten Anhängen. -> Meldungstext oder None (läuft schon)."""
    if not _abruf_sperre.acquire(blocking=False):
        return None
    fabrik = postfach_fabrik or postfach_fuer
    teile, fehlerhaft = [], False
    try:
        seit = (datetime.now() - timedelta(days=ERSTLAUF_TAGE if voll else 3)).date()
        for uid, zweck, konto in abruf_auftraege():
            try:
                if unternehmen_setzen:
                    unternehmen_setzen(uid)
                pf, konto, _ = fabrik(zweck)
                if zweck == "kunden_abruf":
                    neu, dop = abrufen(pf, konto, "auftrag", seit)
                    try:
                        nach = nacharbeit(fabrik("kunden_senden")[0])
                    except Fehler:
                        nach = 0           # kein Sendekonto gewählt: nichts nachzuarbeiten
                    teile.append(f"{konto}: {neu} neue Kundenmails" + (f", {nach} Versand-Einträge nachbearbeitet" if nach else ""))
                else:
                    neu, dop = abrufen(pf, konto, "buchhaltung", seit)
                    erkannt = rechnungen_nachlauf(H["unternehmen"]()) if (rechnungen_nachlauf and neu) else 0
                    teile.append(f"{konto}: {neu} neue Mails für Rechnungen" + (f", {erkannt} Rechnung(en) erkannt" if erkannt else ""))
            except Exception as fehler:
                fehlerhaft = True
                teile.append(f"{konto}: Abruf fehlgeschlagen – {str(fehler)[:160]}")
                print("Mail-Abruf (automatisch):", konto, type(fehler).__name__, str(fehler)[:200], flush=True)
        text = "; ".join(teile) or "kein Postfach zugeordnet"
        AUTOMATIK.update({"letzter_lauf": jetzt(), "meldung": text[:400], "fehler": fehlerhaft})
        return text
    finally:
        _abruf_sperre.release()


def automatik_starten(postfach_fabrik=None, unternehmen_setzen=None, rechnungen_nachlauf=None):
    """Hintergrundfaden: ruft alle zugeordneten Postfächer alle OP_MAIL_ABRUF_MINUTEN Minuten ab (Standard 15).
    Ohne Zugangsdatei, im Testbetrieb oder bei 0 Minuten passiert nichts. Fehler werden angezeigt und protokolliert."""
    import time
    minuten = automatik_minuten()
    AUTOMATIK["minuten"] = minuten
    if not minuten or os.environ.get("TEST_MODUS") == "1":
        AUTOMATIK["meldung"] = "ausgeschaltet"
        return False
    if _automatik["thread"] and _automatik["thread"].is_alive():
        return True

    def lauf():
        time.sleep(60)                 # erst nach dem Start des Programms
        voll = True
        while True:
            try:
                if konten_laden():
                    automatik_lauf(postfach_fabrik, unternehmen_setzen, voll, rechnungen_nachlauf)
                    voll = False
                else:
                    AUTOMATIK["meldung"] = "keine Mail-Zugangsdaten hinterlegt"
            except Exception as fehler:
                print("Mail-Abruf (automatisch):", type(fehler).__name__, str(fehler)[:200], flush=True)
            time.sleep(minuten * 60)
    t = threading.Thread(target=lauf, name="mail-abruf", daemon=True)
    _automatik["thread"] = t
    t.start()
    return True
