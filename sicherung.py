#!/usr/bin/env python3
"""Datensicherung und Wiederherstellung für die OPA PETERS Zentrale.

Was gesichert wird
------------------
* beide Datenbanken, konsistent über ``VACUUM INTO`` – ein einfaches Kopieren
  einer laufenden SQLite-Datei kann einen Zwischenstand erwischen, der sich
  später nicht öffnen lässt
* ``settings.json`` und die übrigen Einstellungsdateien
* Dokumente und Bilder: Uploads, Bestell-PDFs, Bestellbilder, Belegarchiv,
  Monatsexporte, Importe
* eine Liste der Umgebungsvariablen, die der Dienst braucht – **nur die
  Namen, nie die Werte**, damit nach einer Wiederherstellung ablesbar ist,
  was eingerichtet sein muss

Was ausdrücklich **nicht** mitgesichert wird
--------------------------------------------
Der Schlüssel ``buchhaltung/zugang.key``. Er entschlüsselt die
Portal-Zugangsdaten. Läge er im selben Paket wie die verschlüsselten Daten,
wäre die Verschlüsselung wertlos (Befund S8 aus AP01). Für ihn gibt es eine
eigene, getrennt aufzubewahrende Schlüsselsicherung.

Verschlüsselung
---------------
Der Download eines Sicherungspakets ist immer verschlüsselt: der Betreiber
gibt ein Kennwort ein, daraus wird der Schlüssel abgeleitet (scrypt), das
Paket wird damit verschlüsselt ausgeliefert. Das Kennwort wird nirgends
gespeichert – es liegt beim Betreiber, nicht beim Server.

Pakete werden **nie unverschlüsselt abgelegt** – weder auf der Platte des
Servers noch am zweiten Ort. Dafür braucht der Dienst ``SICHERUNG_KENNWORT``
(mindestens 14 Zeichen, geprüft von ``geheimnisse.py``). Fehlt es oder ist es
zu schwach, wird **keine** Sicherung angelegt, und das steht gut sichtbar in
der Verwaltung. Eine fehlende Sicherung ist sichtbar und behebbar; eine
unverschlüsselte, die irgendwo herumliegt, ist es nicht.

Konsequenz für die Wiederherstellung: das Kennwort muss auch dann vorhanden
sein, wenn der Server weg ist. Es gehört in den Passwortspeicher des
Betreibers (docs/WIEDERHERSTELLUNG.md, docs/ZUGANGSDATEN.md).

Dateirechte: Ordner nur für den Dienstbenutzer (0700), Dateien 0600.
"""

import contextlib
import fcntl
import io
import json
import os
import uuid
import shutil
import tarfile
import tempfile
import threading
import time
from datetime import datetime, timedelta

import hashlib

import datenbank as dbk
import geheimnisse
import sicherung_datei
import ressourcen                 # eine schwere Arbeit zur Zeit, Speicher- und Plattenschutz

# ---------------------------------------------------------------- Einstellungen

BASIS = ""
PAKETE = ""
PRUEFSTAND = ""
HISTORIE_PFAD = ""
DATEN_DIR = ""
DATENBANKEN = {}

# Aufbewahrung, konfigurierbar über Umgebungsvariablen
BEHALTEN_TAEGLICH = int(os.environ.get("SICHERUNG_TAEGLICH", "30"))
BEHALTEN_MONATLICH = int(os.environ.get("SICHERUNG_MONATLICH", "12"))
# Zusätzlicher Ort außerhalb des Servers (eingebundenes Laufwerk, zweiter
# Server). Kein kostenpflichtiger Anbieter – der ist noch nicht freigegeben.
EXTERN = os.environ.get("SICHERUNG_EXTERN", "").strip()
# Pflicht: mit diesem Kennwort werden alle Pakete verschlüsselt, auf der Platte
# wie am zweiten Ort. Ohne gültiges Kennwort wird nicht gesichert.
KENNWORT_AUF_PLATTE = os.environ.get("SICHERUNG_KENNWORT", "").strip()


class VerschluesselungFehlt(RuntimeError):
    """Es wurde nichts gesichert, weil die Verschlüsselung nicht in Ordnung ist."""


def verschluesselung_problem():
    """Warum gerade nicht gesichert werden darf – leer, wenn alles in Ordnung ist."""
    if not KENNWORT_AUF_PLATTE:
        return ("Das Kennwort für die Verschlüsselung (SICHERUNG_KENNWORT) ist nicht "
                "eingerichtet. Es wird nichts unverschlüsselt gespeichert, deshalb "
                "wird derzeit gar nicht gesichert.")
    grund = geheimnisse.schwaches_geheimnis(KENNWORT_AUF_PLATTE, geheimnisse.MIN_SICHERUNG)
    if grund:
        return (f"Das Kennwort für die Verschlüsselung (SICHERUNG_KENNWORT) ist zu "
                f"schwach: {grund}. Es wird nichts unverschlüsselt gespeichert, "
                f"deshalb wird derzeit gar nicht gesichert.")
    return ""


def schuetzen(pfad):
    """Rechte nur für den Dienstbenutzer: Ordner 0700, Dateien 0600."""
    try:
        os.chmod(pfad, 0o700 if os.path.isdir(pfad) else 0o600)
    except OSError:
        pass
# Uhrzeit des Nachtlaufs
STUNDE = int(os.environ.get("SICHERUNG_STUNDE", "3"))

# Diese Umgebungsvariablen braucht der Dienst. Gesichert werden nur die Namen.
ERWARTETE_VARIABLEN = [
    "DATA_DIR", "HOST", "PORT", "ADMIN_PIN", "APP_SECRET",
    "CENTRAL_EMAIL", "PUBLIC_BASE_URL",
    "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM",
    "PUSH_VAPID_PUBLIC_KEY", "PUSH_VAPID_PRIVATE_KEY", "PUSH_CONTACT_EMAIL",
    "WEBSHOP_SECRET", "COCKPIT_API_TOKEN",
    "BUYER_PIN_BOSS", "BUYER_PIN_FILIALISTEN_EIS",
    "BUYER_PIN_FILIALISTEN_FEINE_KOST", "BUYER_PIN_PRODUZENTEN",
    "SICHERUNG_EXTERN", "SICHERUNG_KENNWORT",
]

# Ordner mit Dokumenten und Bildern, relativ zum Datenverzeichnis
DATEN_ORDNER = [
    "uploads", "orders", "order_images", "time_exports", "importe",
    "ablage",   # AP07: gemeinsame Dokumentenablage (Mail-Anhänge, Rechnungen) – fehlte bisher in der Sicherung
    os.path.join("buchhaltung", "archiv"),
    os.path.join("buchhaltung", "uebersprungen"),
    os.path.join("buchhaltung", "export"),     # AP10: erzeugte Steuerberater-Pakete (jede Version mit Prüfsumme in der Buchhaltungsdatenbank)
    "personal_export",                         # AP11: Personalexporte für den Steuerberater (Stände mit Prüfsumme in der Datenbank)
]
EINSTELLUNGS_DATEIEN = ["settings.json"]
# Nie ins Paket: der Schlüssel gehört getrennt aufbewahrt
NIE_MITSICHERN = {os.path.join("buchhaltung", "zugang.key"), "personal.key", "app_secret"}      # AP11: personal.key = Schlüssel der Vergütungsdaten

_lauf_lock = threading.Lock()
_historie_lock = threading.Lock()


@contextlib.contextmanager
def _prozesssperre(name, exklusiv=True, warten=True):
    """Sperre über Dateien, damit sie auch zwischen Prozessen (Programm, Update-Skript, zweiter Start) hält.

    ``name``: "lauf" (nur eine Sicherung zur Zeit, auch beim Aufräumen), "historie" (Lesen-Ändern-Schreiben der Historie),
    "paket" (Pakete in Benutzung: Lesen teilt sich die Sperre, Löschen braucht sie allein).
    Gibt ``True`` zurück, wenn die Sperre erlangt wurde, sonst ``False`` (nur bei ``warten=False``).
    """
    pfad = os.path.join(BASIS, f".sperre_{name}")
    fd = os.open(pfad, os.O_RDWR | os.O_CREAT, 0o600)
    art = (fcntl.LOCK_EX if exklusiv else fcntl.LOCK_SH) | (0 if warten else fcntl.LOCK_NB)
    erlangt = True
    try:
        try:
            fcntl.flock(fd, art)
        except OSError:
            erlangt = False
        yield erlangt
    finally:
        if erlangt:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        os.close(fd)
# Sperre der Anwendung für Schreibvorgänge. Wird beim Einrichten übergeben und
# während des Kopierens der Dateien gehalten, damit niemand mitten im Kopieren
# die Einstellungen ändert.
SCHREIB_SPERRE = None


def init(daten_dir, datenbanken, schreib_sperre=None):
    """Richtet die Sicherungsordner ein.

    ``datenbanken`` ist eine Zuordnung Name -> Pfad, zum Beispiel
    ``{"bestellsystem": "/var/lib/opa-peters/bestellsystem.db", ...}``.
    ``schreib_sperre`` ist die Sperre der Anwendung für Schreibvorgänge; sie
    wird während des Kopierens gehalten, damit die Dateien zueinander passen.
    """
    global BASIS, PAKETE, PRUEFSTAND, HISTORIE_PFAD, DATEN_DIR, DATENBANKEN
    global SCHREIB_SPERRE
    DATEN_DIR = daten_dir
    DATENBANKEN = dict(datenbanken)
    SCHREIB_SPERRE = schreib_sperre
    BASIS = os.path.join(daten_dir, "sicherungen")
    PAKETE = os.path.join(BASIS, "pakete")
    PRUEFSTAND = os.path.join(BASIS, "pruefstand")
    HISTORIE_PFAD = os.path.join(BASIS, "historie.json")
    for ordner in (BASIS, PAKETE, PRUEFSTAND):
        os.makedirs(ordner, exist_ok=True)
        schuetzen(ordner)
    if ressourcen.DATEN is None:
        ressourcen.DATEN = daten_dir
    # Auch alles, was schon da ist (Pakete früherer Stände, Historie)
    for wurzel, ordner, dateien in os.walk(BASIS):
        for name in ordner + dateien:
            schuetzen(os.path.join(wurzel, name))


# ---------------------------------------------------------------- Historie

def _historie_lesen():
    if not HISTORIE_PFAD or not os.path.exists(HISTORIE_PFAD):
        return []
    try:
        with open(HISTORIE_PFAD, "r", encoding="utf-8") as f:
            daten = json.load(f)
        return daten if isinstance(daten, list) else []
    except (OSError, ValueError):
        return []


def _historie_schreiben(eintraege):
    dbk.datei_sicher_schreiben(
        HISTORIE_PFAD, json.dumps(eintraege[-400:], indent=2, ensure_ascii=False)
    )
    schuetzen(HISTORIE_PFAD)


def _historie_ergaenzen(eintrag):
    with _historie_lock, _prozesssperre("historie"):
        eintraege = _historie_lesen()
        eintraege.append(eintrag)
        _historie_schreiben(eintraege)
    return eintrag


def _historie_aendern(aenderung):
    """Ändert Einträge der Historie atomar. ``aenderung(eintraege)`` verändert die Liste an Ort und Stelle."""
    with _historie_lock, _prozesssperre("historie"):
        eintraege = _historie_lesen()
        aenderung(eintraege)
        _historie_schreiben(eintraege)


def liste(nur_erfolgreiche=False):
    """Die Sicherungshistorie, neueste zuerst."""
    eintraege = _historie_lesen()
    if nur_erfolgreiche:
        eintraege = [e for e in eintraege if e.get("erfolg")]
    # Gleiche Zeit (Altbestand mit Sekundenstempel) darf die Reihenfolge nicht dem Zufall überlassen:
    # die laufende Nummer entscheidet, bei Altbeständen die Einfügereihenfolge.
    reihe = sorted(enumerate(eintraege), key=lambda p: (p[1].get("zeit", ""), p[1].get("nr", 0), p[0]), reverse=True)
    return [e for _, e in reihe]


def eintrag(kennung):
    treffer = [e for e in _historie_lesen() if e.get("id") == kennung]
    return treffer[-1] if treffer else None


def status():
    """Kurzfassung für die Übersicht im Adminbereich."""
    eintraege = liste()
    erfolgreiche = [e for e in eintraege if e.get("erfolg")]
    letzte = erfolgreiche[0] if erfolgreiche else None
    letzter_fehler = next((e for e in eintraege if not e.get("erfolg")), None)
    warnung = ""
    if not letzte:
        warnung = "Es gibt noch keine erfolgreiche Sicherung."
    else:
        alter = _alter_in_stunden(letzte.get("zeit", ""))
        if alter is None:
            warnung = "Der Zeitpunkt der letzten Sicherung ist unklar."
        elif alter > 36:
            warnung = f"Die letzte Sicherung ist {int(alter)} Stunden alt."
    if letzter_fehler and (not letzte or letzter_fehler.get("zeit", "") > letzte.get("zeit", "")):
        warnung = "Die letzte Sicherung ist fehlgeschlagen: " + str(letzter_fehler.get("fehler", ""))

    # Zweiter Ort: getrennt von der lokalen Sicherung bewertet. Eine
    # erfolgreiche lokale Sicherung darf einen fehlgeschlagenen externen
    # Versuch nicht überdecken.
    verschluesselung = verschluesselung_problem()
    extern_status = "nicht_eingerichtet"
    extern_warnung = ""
    letzte_extern = None
    if EXTERN:
        extern_status = "ok"
        letzter_versuch = next(
            (e for e in eintraege if e.get("extern_status") in ("ok", "fehlgeschlagen")), None
        )
        letzte_extern = next((e for e in eintraege if e.get("extern_status") == "ok"), None)
        if not os.path.isdir(EXTERN):
            extern_status = "fehlgeschlagen"
            extern_warnung = f"Der externe Sicherungsort {EXTERN} ist nicht erreichbar."
        elif letzter_versuch and letzter_versuch.get("extern_status") == "fehlgeschlagen":
            extern_status = "fehlgeschlagen"
            extern_warnung = (
                "Die EXTERNE Sicherung ist fehlgeschlagen – die lokale Sicherung vom "
                f"{str(letzter_versuch.get('zeit', ''))[:16].replace('T', ' ')} war "
                f"erfolgreich. Grund: {letzter_versuch.get('extern_fehler', 'unbekannt')}"
            )
        elif not letzte_extern:
            extern_status = "fehlgeschlagen"
            extern_warnung = "Es gibt noch keine erfolgreiche externe Sicherung."
        else:
            alter_extern = _alter_in_stunden(letzte_extern.get("zeit", ""))
            if alter_extern is None or alter_extern > 36:
                extern_status = "fehlgeschlagen"
                extern_warnung = (
                    "Die letzte erfolgreiche externe Sicherung ist "
                    f"{int(alter_extern) if alter_extern is not None else '?'} Stunden alt."
                )
    return {
        "verschluesselung_problem": verschluesselung,
        "verschluesselung_ok": not verschluesselung,
        "schluessel": schluessel_zustand(),
        "schluessel_kritisch": schluessel_kritisch(),
        "extern_status": extern_status,
        "extern_warnung": extern_warnung,
        "letzte_extern": letzte_extern,
        "letzte": letzte,
        "letzter_fehler": letzter_fehler,
        "anzahl": len(erfolgreiche),
        "warnung": warnung,
        "extern": EXTERN,
        "extern_bereit": bool(EXTERN and os.path.isdir(EXTERN)),
        "auf_platte_verschluesselt": not verschluesselung,
        "behalten_taeglich": BEHALTEN_TAEGLICH,
        "behalten_monatlich": BEHALTEN_MONATLICH,
    }


def _alter_in_stunden(zeit_text):
    try:
        zeit = datetime.fromisoformat(zeit_text)
    except (TypeError, ValueError):
        return None
    return (datetime.now() - zeit).total_seconds() / 3600


# ---------------------------------------------------------------- Verschlüsselung

def _schluessel_aus_kennwort(kennwort, salz):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    import base64
    roh = Scrypt(salt=salz, length=32, n=2 ** 15, r=8, p=1).derive(
        kennwort.encode("utf-8")
    )
    return base64.urlsafe_b64encode(roh)


def verschluesseln(daten, kennwort):
    """Verschlüsselt Bytes mit einem Kennwort.

    Das Ergebnis trägt vorn eine Kennung und das Salz, damit es sich ohne
    weitere Angaben wieder entschlüsseln lässt.
    """
    from cryptography.fernet import Fernet
    salz = os.urandom(16)
    kasten = Fernet(_schluessel_aus_kennwort(kennwort, salz))
    return b"OPSIC1\n" + salz + kasten.encrypt(daten)


def entschluesseln(daten, kennwort):
    from cryptography.fernet import Fernet
    if not daten.startswith(b"OPSIC1\n"):
        raise ValueError("Das ist keine verschlüsselte OPA-PETERS-Sicherung.")
    salz = daten[7:23]
    kasten = Fernet(_schluessel_aus_kennwort(kennwort, salz))
    return kasten.decrypt(daten[23:])


# ---------------------------------------------------------------- Erzeugen

def erzeugen(art="manuell", durch=""):
    """Erzeugt ein Sicherungspaket – nie gleichzeitig mit einer anderen schweren Arbeit (Mail-Abruf, Wiederherstellungsprobe)."""
    with ressourcen.schwer("sicherung"):
        return _erzeugen(art, durch)


def platz_reicht(ziel_ordner=None):
    """Reicht der Plattenplatz für eine weitere Sicherung? -> (ja, Text).

    Eine Sicherung braucht zwischenzeitlich etwa das Dreifache der Daten (Kopie, gepacktes Archiv,
    verschlüsseltes Paket). Gemessen wird an der Größe des letzten erfolgreichen Pakets."""
    erfolgreiche = [e for e in liste(nur_erfolgreiche=True) if e.get("bytes")]
    groesse = int(erfolgreiche[0]["bytes"]) if erfolgreiche else 0
    frei = shutil.disk_usage(ziel_ordner or BASIS).free
    noetig = 3 * groesse + 1024 ** 3
    if frei < noetig:
        return False, (f"Zu wenig Plattenplatz für eine Sicherung: frei {frei / 1e9:.1f} GB, nötig etwa {noetig / 1e9:.1f} GB. "
                       "Bitte alte Sicherungen auslagern oder den Speicher erweitern.")
    return True, ""


def _erzeugen(art="manuell", durch=""):
    """Erzeugt ein Sicherungspaket.

    Gibt den Historieneintrag zurück. Scheitert etwas, steht der Fehler im
    Eintrag und ``erfolg`` ist False – sichtbar im Adminbereich, nicht nur im
    Protokoll.
    """
    if not BASIS:
        raise RuntimeError("Die Sicherung ist nicht eingerichtet (init fehlt).")
    with _lauf_lock, _prozesssperre("lauf"):
        begonnen = time.time()
        stempel = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        kennung = _neue_kennung(stempel, art)
        arbeits_ordner = os.path.join(BASIS, f".arbeit_{kennung}")
        paket_pfad = os.path.join(PAKETE, f"opa-peters_{kennung}.tar.gz")
        eintrag_neu = {
            "id": kennung,
            "zeit": datetime.now().isoformat(timespec="microseconds"),
            "nr": _naechste_nummer(),
            "art": art,
            "durch": durch,
            "erfolg": False,
            "fehler": "",
            "datei": "",
            "bytes": 0,
            "zaehlstand": {},
            "dauer_s": 0,
            "extern": "",
            "extern_status": "nicht_eingerichtet" if not EXTERN else "offen",
            "extern_fehler": "",
            "verschluesselt": False,
        }
        try:
            problem = verschluesselung_problem()
            if problem:
                raise VerschluesselungFehlt(problem)
            ja, grund = platz_reicht()
            if not ja:
                raise RuntimeError(grund)      # sichtbar als fehlgeschlagene Sicherung, statt die Platte vollzuschreiben
            os.makedirs(arbeits_ordner, exist_ok=True)
            schuetzen(arbeits_ordner)
            # Datenbanken und Einstellungen werden unter der Schreibsperre der
            # Anwendung erfasst (passen zueinander). Die großen Dateiordner
            # (PDFs, Ablage) werden DANACH ohne Sperre kopiert: Dateien kommen
            # dort nur hinzu, die Kopie enthält also mindestens alles, worauf
            # die gesicherte Datenbank verweist. Früher blieb die Sperre für die
            # gesamte Kopie (bei über 1 GB mehrere Minuten) gesetzt – in dieser
            # Zeit konnte keine Bestellung gespeichert werden.
            if SCHREIB_SPERRE is not None:
                with SCHREIB_SPERRE:
                    zaehlstand = _datenbanken_sichern(arbeits_ordner)
                    _einstellungen_sichern(arbeits_ordner)
            else:
                zaehlstand = _datenbanken_sichern(arbeits_ordner)
                _einstellungen_sichern(arbeits_ordner)
            _dateien_sichern(arbeits_ordner, mit_einstellungen=False)
            _umgebung_sichern(arbeits_ordner, zaehlstand)
            inhalt_zaehlung = _inhalt_zaehlen(arbeits_ordner)   # vor dem Verschlüsseln: danach ist das Paket nicht mehr lesbar
            # Kein benanntes Klartextarchiv; auch nach einem Prozessabbruch
            # bleibt höchstens eine verschlüsselte Teildatei zurück.
            paket_pfad = _paket_packen_verschluesseln(arbeits_ordner, paket_pfad)
            eintrag_neu["verschluesselt"] = True
            eintrag_neu["datei"] = os.path.basename(paket_pfad)
            eintrag_neu["bytes"] = os.path.getsize(paket_pfad)
            eintrag_neu["zaehlstand"] = zaehlstand
            eintrag_neu["inhalt"] = inhalt_zaehlung
            eintrag_neu["erfolg"] = True
            if EXTERN:
                # Eigener Versuch: scheitert nur der zweite Ort, bleibt die
                # lokale Sicherung erfolgreich – aber der Fehler steht
                # ausdrücklich als Fehler der EXTERNEN Sicherung im Eintrag.
                try:
                    eintrag_neu["extern"] = _extern_ablegen(paket_pfad)
                    eintrag_neu["extern_status"] = "ok"
                except Exception as extern_fehler:
                    eintrag_neu["extern_status"] = "fehlgeschlagen"
                    eintrag_neu["extern_fehler"] = f"{type(extern_fehler).__name__}: {extern_fehler}"
        except VerschluesselungFehlt as fehler:
            eintrag_neu["fehler"] = str(fehler)
        except Exception as fehler:  # bewusst weit: eine gescheiterte Sicherung muss sichtbar werden
            eintrag_neu["fehler"] = f"{type(fehler).__name__}: {fehler}"
        finally:
            shutil.rmtree(arbeits_ordner, ignore_errors=True)
            eintrag_neu["dauer_s"] = round(time.time() - begonnen, 1)
        _historie_ergaenzen(eintrag_neu)
        if eintrag_neu["erfolg"]:
            _aufraeumen_intern()
            extern_nachholen(_unter_lauf_sperre=True)
        return eintrag_neu


def _neue_kennung(stempel, art):
    """Dauerhaft eindeutig: Zeitstempel, Art und Zufallsanteil. Eine Kennung, die schon in der Historie
    oder als Datei vorkommt, wird nie vergeben (auch nicht bei mehreren Sicherungen in derselben Sekunde)."""
    vorhanden = {e.get("id") for e in _historie_lesen()}
    while True:
        kennung = f"{stempel}_{art}_{uuid.uuid4().hex[:8]}"
        if kennung not in vorhanden and not os.path.exists(os.path.join(PAKETE, f"opa-peters_{kennung}.tar.gz.verschluesselt")):
            return kennung


def _naechste_nummer():
    return max([int(e.get("nr", 0) or 0) for e in _historie_lesen()] + [0]) + 1


def extern_nachholen(_unter_lauf_sperre=False):
    """Versucht fehlgeschlagene oder offene Kopien an den zweiten Ort erneut (nur für noch vorhandene Pakete)."""
    if not EXTERN:
        return 0
    def lauf():
        n = 0
        for e in _historie_lesen():
            if not e.get("erfolg") or e.get("extern_status") not in ("fehlgeschlagen", "offen") or e.get("entfernt") or not e.get("datei"):
                continue
            pfad = os.path.join(PAKETE, e["datei"])
            if not os.path.exists(pfad):
                continue
            try:
                ziel = _extern_ablegen(pfad)
                status = ("ok", ziel, "")
            except Exception as fehler:
                status = ("fehlgeschlagen", "", f"{type(fehler).__name__}: {fehler}")
            def setzen(eintraege, kennung=e["id"], nr=e.get("nr"), status=status):
                for x in eintraege:
                    if x.get("id") == kennung and x.get("nr") == nr:
                        x["extern_status"], x["extern"], x["extern_fehler"] = status
            _historie_aendern(setzen)
            n += 1 if status[0] == "ok" else 0
        return n
    if _unter_lauf_sperre:
        return lauf()
    with _lauf_lock, _prozesssperre("lauf"):
        return lauf()


def _inhalt_aus_json(paket_pfad):
    """Liest die Inhaltsangaben aus dem gerade erzeugten Paket zurück."""
    try:
        oeffnen = paket_pfad
        if paket_pfad.endswith(".verschluesselt"):
            return {}
        with tarfile.open(oeffnen, "r:gz") as paket:
            datei = paket.extractfile("inhalt.json")
            if not datei:
                return {}
            return json.loads(datei.read().decode("utf-8")).get("inhalt", {})
    except Exception:
        return {}


def _datenbanken_sichern(ziel_ordner):
    """Beide Datenbanken konsistent herausschreiben und prüfen."""
    ordner = os.path.join(ziel_ordner, "datenbanken")
    os.makedirs(ordner, exist_ok=True)
    zaehlstand = {}
    for name, pfad in DATENBANKEN.items():
        if not os.path.exists(pfad):
            continue
        ziel = os.path.join(ordner, f"{name}.db")
        dbk.kopieren(pfad, ziel)
        in_ordnung, grund = dbk.pruefen(ziel)
        if not in_ordnung:
            raise RuntimeError(f"Sicherung von {name} nicht brauchbar: {grund}")
        con = dbk.verbinden(ziel)
        try:
            zaehlstand[name] = dbk.zaehlstand(con)
        finally:
            con.close()
    if not zaehlstand:
        raise RuntimeError("Keine Datenbank gefunden, die gesichert werden könnte.")
    return zaehlstand


def _einstellungen_sichern(ziel_ordner):
    ordner = os.path.join(ziel_ordner, "daten")
    os.makedirs(ordner, exist_ok=True)
    for name in EINSTELLUNGS_DATEIEN:
        quelle = os.path.join(DATEN_DIR, name)
        if os.path.exists(quelle):
            shutil.copy2(quelle, os.path.join(ordner, name))


def _kopieren_tolerant(quelle, ziel, *, follow_symlinks=True):
    """Wie copy2; eine Datei, die während der Kopie gelöscht wurde, wird übergangen statt die ganze Sicherung abzubrechen."""
    try:
        return shutil.copy2(quelle, ziel, follow_symlinks=follow_symlinks)
    except FileNotFoundError:
        return ziel


def _dateien_sichern(ziel_ordner, mit_einstellungen=True):
    ordner = os.path.join(ziel_ordner, "daten")
    os.makedirs(ordner, exist_ok=True)
    if mit_einstellungen:
        _einstellungen_sichern(ziel_ordner)
    for rel in DATEN_ORDNER:
        quelle = os.path.join(DATEN_DIR, rel)
        if not os.path.isdir(quelle):
            continue
        ziel = os.path.join(ordner, rel)
        os.makedirs(os.path.dirname(ziel) or ziel, exist_ok=True)
        shutil.copytree(quelle, ziel, dirs_exist_ok=True, copy_function=_kopieren_tolerant)
    # Sicherheitsnetz: falls ein Schlüssel über einen der Ordner mitgekommen ist
    for rel in NIE_MITSICHERN:
        versehen = os.path.join(ordner, rel)
        if os.path.exists(versehen):
            os.remove(versehen)


def _inhalt_zaehlen(ziel_ordner):
    """Zählt, was im Paket liegt – Grundlage für die Prüfung beim Zurückspielen."""
    daten = os.path.join(ziel_ordner, "daten")
    zahl = {"dateien_gesamt": 0, "je_ordner": {}}
    for rel in DATEN_ORDNER:
        pfad = os.path.join(daten, rel)
        anzahl = 0
        if os.path.isdir(pfad):
            anzahl = sum(len(d) for _, _, d in os.walk(pfad))
        zahl["je_ordner"][rel] = anzahl
        zahl["dateien_gesamt"] += anzahl
    for name in EINSTELLUNGS_DATEIEN:
        if os.path.exists(os.path.join(daten, name)):
            zahl["dateien_gesamt"] += 1
            zahl["je_ordner"][name] = 1
        else:
            zahl["je_ordner"][name] = 0
    return zahl


def _umgebung_sichern(ziel_ordner, zaehlstand):
    """Nur die Namen der gesetzten Umgebungsvariablen, nie die Werte."""
    gesetzt = sorted(n for n in ERWARTETE_VARIABLEN if os.environ.get(n))
    fehlend = sorted(n for n in ERWARTETE_VARIABLEN if not os.environ.get(n))
    inhalt = {
        "erzeugt": datetime.now().isoformat(timespec="seconds"),
        "inhalt": _inhalt_zaehlen(ziel_ordner),
        "hinweis": (
            "Diese Datei enthält KEINE Geheimnisse, nur die Namen der "
            "Umgebungsvariablen. Nach einer Wiederherstellung müssen die "
            "Werte auf dem Server neu eingetragen werden."
        ),
        "umgebungsvariablen_gesetzt": gesetzt,
        "umgebungsvariablen_nicht_gesetzt": fehlend,
        "datenbanken": sorted(DATENBANKEN),
        "zaehlstand": zaehlstand,
        "nicht_mitgesichert": sorted(NIE_MITSICHERN),
    }
    with open(os.path.join(ziel_ordner, "inhalt.json"), "w", encoding="utf-8") as f:
        json.dump(inhalt, f, indent=2, ensure_ascii=False)


def _paket_packen_verschluesseln(quell_ordner, paket_pfad):
    ziel = paket_pfad + ".verschluesselt"
    ordner = os.path.dirname(ziel)
    fd, neben = tempfile.mkstemp(prefix=".verschluesselt-", suffix=".teil", dir=ordner)
    try:
        with os.fdopen(fd, "wb") as verschluesselt:
            with tempfile.TemporaryFile(mode="w+b", dir=ordner) as klar:
                with tarfile.open(fileobj=klar, mode="w:gz") as paket:
                    for name in sorted(os.listdir(quell_ordner)):
                        paket.add(os.path.join(quell_ordner, name), arcname=name)
                klar.seek(0)
                sicherung_datei.verschluesseln(klar, verschluesselt, KENNWORT_AUF_PLATTE, _schluessel_aus_kennwort)
            verschluesselt.flush()
            os.fsync(verschluesselt.fileno())
        os.replace(neben, ziel)
    finally:
        if os.path.exists(neben):
            os.remove(neben)
    return ziel


def paket_lesbar(pfad, kennwort):
    return sicherung_datei.lesbar(pfad, kennwort, _schluessel_aus_kennwort)


def _extern_ablegen(paket_pfad):
    """Zweite Ablage außerhalb des Servers, wenn ein Ort eingerichtet ist."""
    if not paket_pfad.endswith(".verschluesselt"):
        raise RuntimeError("Ein unverschlüsseltes Paket wird nie extern abgelegt.")
    if not os.path.isdir(EXTERN):
        raise RuntimeError(
            f"Der externe Sicherungsort {EXTERN} ist nicht erreichbar."
        )
    ziel = os.path.join(EXTERN, os.path.basename(paket_pfad))
    neben = ziel + ".teil"
    try:
        alte_maske = os.umask(0o077)
        try:
            shutil.copyfile(paket_pfad, neben)
        finally:
            os.umask(alte_maske)
        # Nicht darauf vertrauen, dass das Kopieren geklappt hat: nachprüfen
        if _pruefsumme(neben) != _pruefsumme(paket_pfad):
            raise RuntimeError("Die Kopie am externen Ort stimmt nicht mit dem Paket überein.")
        os.replace(neben, ziel)
        schuetzen(ziel)
    finally:
        if os.path.exists(neben):
            try:
                os.remove(neben)
            except OSError:
                pass
    return ziel


def _pruefsumme(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------- Aufräumen

def aufraeumen():
    """Alte Pakete nach den eingestellten Fristen entfernen (siehe ``_aufraeumen_intern``).

    Nie gleichzeitig mit einer laufenden Sicherung, und nie ein Paket, das gerade gelesen wird
    (Download, Prüfwiederherstellung): dann wird das Aufräumen auf das nächste Mal verschoben."""
    with _lauf_lock, _prozesssperre("lauf"):
        return _aufraeumen_intern()


def _aufraeumen_intern():
    """Behalten werden die letzten ``BEHALTEN_TAEGLICH`` vorhandenen Pakete sowie je Monat das jüngste,
    für ``BEHALTEN_MONATLICH`` Monate. Diese Fristen ersetzen keine gesetzlichen Belegaufbewahrungsfristen –
    Belege selbst liegen weiterhin im Datenverzeichnis. Entfernte Pakete bleiben in der Historie als „entfernt“
    stehen (nachvollziehbar, nicht mehr wiederherstellbar). Unbekannte Dateien werden erst nach einem Tag angefasst."""
    with _prozesssperre("paket", exklusiv=True, warten=False) as frei:
        if not frei:
            return []                                   # ein Paket ist in Benutzung: später aufräumen
        eintraege = [e for e in liste(nur_erfolgreiche=True) if e.get("datei") and not e.get("entfernt")
                     and os.path.exists(os.path.join(PAKETE, e["datei"]))]
        behalten = set()
        for e in eintraege[:BEHALTEN_TAEGLICH]:
            behalten.add(e["datei"])
        je_monat = {}
        for e in eintraege:
            monat = str(e.get("zeit", ""))[:7]
            if monat and monat not in je_monat:
                je_monat[monat] = e["datei"]
        for monat in sorted(je_monat, reverse=True)[:BEHALTEN_MONATLICH]:
            behalten.add(je_monat[monat])
        bekannt = {e.get("datei") for e in _historie_lesen() if e.get("datei")}
        entfernt = []
        jetzt = time.time()
        for name in os.listdir(PAKETE):
            if name in behalten:
                continue
            pfad = os.path.join(PAKETE, name)
            if name not in bekannt and jetzt - os.path.getmtime(pfad) < 86400:
                continue                                # unbekannt und frisch: vielleicht gerade im Entstehen
            try:
                os.remove(pfad)
                entfernt.append(name)
            except OSError:
                pass
        if entfernt:
            def markieren(eintraege_, weg=set(entfernt)):
                for x in eintraege_:
                    if x.get("datei") in weg:
                        x["entfernt"] = True
            _historie_aendern(markieren)
        # Reste abgebrochener Läufe (Arbeitsordner, halbe Kopien) – wir halten die Laufsperre, es gibt keinen anderen Lauf
        for name in os.listdir(BASIS):
            pfad = os.path.join(BASIS, name)
            if name.startswith(".arbeit_") and jetzt - os.path.getmtime(pfad) > 7200:
                shutil.rmtree(pfad, ignore_errors=True)
        if EXTERN and os.path.isdir(EXTERN):
            for name in os.listdir(EXTERN):
                pfad = os.path.join(EXTERN, name)
                if name.endswith(".teil") and jetzt - os.path.getmtime(pfad) > 7200:
                    try:
                        os.remove(pfad)
                    except OSError:
                        pass
        return entfernt


# ---------------------------------------------------------------- Download

def paket_pfad(kennung):
    e = eintrag(kennung)
    if not e or not e.get("datei") or e.get("entfernt"):
        return None
    pfad = os.path.join(PAKETE, e["datei"])
    return pfad if os.path.exists(pfad) else None


@contextlib.contextmanager
def download_datei(kennung, kennwort):
    """Verschlüsselter Download ohne großes Paket im Arbeitsspeicher."""
    grund = geheimnisse.schwaches_geheimnis(kennwort, geheimnisse.MIN_DOWNLOAD)
    if grund:
        raise ValueError(f"Das Kennwort für die Datei ist zu schwach: {grund}. "
                         f"Bitte mindestens {geheimnisse.MIN_DOWNLOAD} Zeichen, "
                         "am besten mehrere zufällige Wörter.")
    with tempfile.TemporaryFile(mode="w+b", dir=PAKETE) as ausgabe:
        with _prozesssperre("paket", exklusiv=False):
            pfad = paket_pfad(kennung)
            if not pfad:
                raise ValueError("Diese Sicherung ist nicht mehr vorhanden.")
            with paket_lesbar(pfad, KENNWORT_AUF_PLATTE) as quelle:
                sicherung_datei.verschluesseln(quelle, ausgabe, kennwort, _schluessel_aus_kennwort)
        groesse = ausgabe.tell()
        ausgabe.seek(0)
        yield ausgabe, groesse, f"opa-peters-sicherung_{kennung}.tar.gz.verschluesselt"


# ---------------------------------------------------------------- Wiederherstellen

def pruefwiederherstellung(kennung, kennwort=""):
    """Prüft eine Sicherung und räumt danach den entschlüsselten Prüfstand ab.

    Der Prüfstand enthält die vollständig ausgepackten Datenbanken. Er darf
    nach der Prüfung nicht liegen bleiben – dort wären Kundendaten und
    Einstellungen unverschlüsselt auf der Platte.
    """
    try:
        with ressourcen.schwer("wiederherstellungsprobe"):
            bericht = _pruefwiederherstellung_intern(kennung, kennwort)
    finally:
        pruefstand_aufraeumen(kennung)
    bericht["verzeichnis"] = "(nach der Prüfung gelöscht)"
    return bericht


def _pruefwiederherstellung_intern(kennung, kennwort=""):
    """Spielt eine Sicherung in ein Prüfverzeichnis zurück und vergleicht.

    Ändert **nichts** am laufenden Betrieb: alles landet unter
    ``sicherungen/pruefstand``. Das ist die Prüfung, die der Masterauftrag
    verlangt, bevor eine Migration überhaupt in Betracht kommt.

    Gibt einen Bericht zurück: was ausgepackt wurde, ob beide Datenbanken
    lesbar sind und ob die Zählstände zum Zeitpunkt der Sicherung passen.
    """
    e = eintrag(kennung)
    if not e:
        raise ValueError("Diese Sicherung steht nicht in der Historie.")
    ziel = os.path.join(PRUEFSTAND, kennung)
    shutil.rmtree(ziel, ignore_errors=True)
    os.makedirs(ziel, mode=0o700, exist_ok=True)
    with _prozesssperre("paket", exklusiv=False):
        pfad = paket_pfad(kennung)
        if not pfad:
            raise ValueError("Die Paketdatei ist nicht mehr vorhanden.")
        with paket_lesbar(pfad, kennwort or KENNWORT_AUF_PLATTE) as quelle:
            with tarfile.open(fileobj=quelle, mode="r:gz") as paket:
                _sicher_auspacken(paket, ziel)

    bericht = {
        "id": kennung,
        "verzeichnis": ziel,
        "datenbanken": {},
        "dateien": 0,
        "abweichungen": [],
        "erfolg": True,
        "meldungen": [],
        "pruefungen": [],   # (Was, Ergebnis, Bemerkung)
    }

    def pruefung(was, in_ordnung, bemerkung=""):
        bericht["pruefungen"].append((was, bool(in_ordnung), bemerkung))
        if not in_ordnung:
            bericht["erfolg"] = False

    erwartet = e.get("zaehlstand") or {}
    for name in sorted(DATENBANKEN):
        db_pfad = os.path.join(ziel, "datenbanken", f"{name}.db")
        if not os.path.exists(db_pfad):
            bericht["erfolg"] = False
            bericht["meldungen"].append(f"{name}: in der Sicherung nicht enthalten")
            continue
        in_ordnung, grund = dbk.pruefen(db_pfad)
        if not in_ordnung:
            bericht["erfolg"] = False
            bericht["meldungen"].append(f"{name}: {grund}")
            continue
        con = dbk.verbinden(db_pfad)
        try:
            jetzt = dbk.zaehlstand(con)
        finally:
            con.close()
        bericht["datenbanken"][name] = jetzt
        abweichungen = dbk.zaehlstand_vergleich(erwartet.get(name, {}), jetzt)
        if abweichungen:
            bericht["erfolg"] = False
            bericht["abweichungen"].extend((name,) + a for a in abweichungen)

    for name in sorted(DATENBANKEN):
        pruefung(
            f"Datenbank {name} lesbar und Zeilenzahlen gleich",
            name in bericht["datenbanken"]
            and not [a for a in bericht["abweichungen"] if a[0] == name],
        )

    daten_ordner = os.path.join(ziel, "daten")
    if os.path.isdir(daten_ordner):
        bericht["dateien"] = sum(len(dateien) for _, _, dateien in os.walk(daten_ordner))

    # ---- Einstellungen ----
    einstellungen_pfad = os.path.join(daten_ordner, "settings.json")
    einstellungen = None
    if os.path.exists(einstellungen_pfad):
        try:
            with open(einstellungen_pfad, encoding="utf-8") as f:
                einstellungen = json.load(f)
            pruefung("Einstellungen vorhanden und lesbar", True,
                     f"{len(einstellungen)} Einträge")
        except (OSError, ValueError) as fehler:
            pruefung("Einstellungen vorhanden und lesbar", False, str(fehler))
    else:
        pruefung("Einstellungen vorhanden und lesbar", False, "settings.json fehlt")

    if isinstance(einstellungen, dict):
        standorte = [s for s in einstellungen.get("locations") or []
                     if isinstance(s, dict)]
        mit_passwort = [s for s in standorte if s.get("password")]
        pruefung("Standorte in den Einstellungen", bool(standorte),
                 f"{len(standorte)} Standorte, {len(mit_passwort)} mit Passwort")
        klartext = [s.get("id") for s in mit_passwort
                    if not str(s.get("password", "")).startswith(("pbkdf2$", "sha256:"))]
        pruefung("Keine Klartextpasswörter in der Sicherung", not klartext,
                 ("betroffen: " + ", ".join(map(str, klartext))) if klartext else "")

    # ---- Dokumente und Bilder ----
    erwartet_inhalt = (e.get("inhalt") or {}).get("je_ordner") or {}
    if erwartet_inhalt:
        fehlend = []
        for rel, anzahl in sorted(erwartet_inhalt.items()):
            if rel in EINSTELLUNGS_DATEIEN:
                continue
            pfad = os.path.join(daten_ordner, rel)
            jetzt = sum(len(d) for _, _, d in os.walk(pfad)) if os.path.isdir(pfad) else 0
            if jetzt != anzahl:
                fehlend.append(f"{rel}: {anzahl} erwartet, {jetzt} gefunden")
        pruefung("Dokumente, Bilder und Belegarchiv vollständig", not fehlend,
                 "; ".join(fehlend) if fehlend else
                 f"{bericht['dateien']} Dateien, Ordner stimmen")
    else:
        pruefung("Dokumente, Bilder und Belegarchiv vollständig", True,
                 f"{bericht['dateien']} Dateien (keine Vergleichszahlen im Paket)")

    # ---- Konten, Rechte, Standortzuordnungen ----
    haupt = os.path.join(ziel, "datenbanken", "bestellsystem.db")
    if os.path.exists(haupt):
        con = dbk.verbinden(haupt)
        try:
            def zahl(abfrage):
                try:
                    return int(con.execute(abfrage).fetchone()[0])
                except Exception:
                    return -1
            konten = zahl("SELECT COUNT(*) FROM sich_benutzer")
            rollen = zahl("SELECT COUNT(*) FROM sich_benutzer_rollen")
            unternehmen = zahl("SELECT COUNT(*) FROM unternehmen")
            zuordnungen = zahl("SELECT COUNT(*) FROM unternehmen_standorte")
            codes = zahl("SELECT COUNT(*) FROM sich_codes")
            pruefung("Benutzerkonten in der Sicherung", konten >= 0,
                     f"{konten} Konten")
            pruefung("Berechtigungen (Rollen) in der Sicherung", rollen >= 0,
                     f"{rollen} Rollenzuordnungen")
            pruefung("Unternehmen in der Sicherung", unternehmen >= 1,
                     f"{unternehmen} Unternehmen")
            pruefung("Standortzuordnungen in der Sicherung", zuordnungen >= 0,
                     f"{zuordnungen} Zuordnungen")
            pruefung("Wiederherstellungscodes in der Sicherung", codes >= 0,
                     f"{codes} Codes")
            if konten > 0:
                offen = zahl("SELECT COUNT(*) FROM sich_benutzer WHERE passwort=''")
                pruefung("Alle Konten haben ein gespeichertes Passwort", offen == 0,
                         f"{offen} ohne Passwort" if offen else "")
        finally:
            con.close()

    # ---- Vergütungsdaten: mit dem vorhandenen Schlüssel lesbar? (AP11) ----
    if os.path.exists(haupt) and PERSONAL_LESETEST:
        con = dbk.verbinden(haupt)
        try:
            try:
                zeilen = [r[0] for r in con.execute("SELECT betrag_enc FROM pers_verguetung ORDER BY id LIMIT 50")]
            except Exception:
                zeilen = None
        finally:
            con.close()
        if zeilen:
            fehlerzahl = 0
            for token in zeilen:
                try:
                    PERSONAL_LESETEST(token)
                except Exception:
                    fehlerzahl += 1
            pruefung("Vergütungsdaten sind mit dem vorhandenen Schlüssel (personal.key) lesbar", fehlerzahl == 0,
                     f"{len(zeilen)} Einträge geprüft" if not fehlerzahl else f"{fehlerzahl} von {len(zeilen)} nicht lesbar – falscher oder fehlender Schlüssel (KRITISCH)")

    # ---- Schlüssel: absichtlich nicht im Paket ----
    schluessel_drin = [rel for rel in NIE_MITSICHERN
                       if os.path.exists(os.path.join(daten_ordner, rel))]
    pruefung("Schlüssel liegt NICHT im Paket (gehört getrennt aufbewahrt)",
             not schluessel_drin,
             ", ".join(schluessel_drin) if schluessel_drin else
             "getrennte Schlüsselsicherung nötig – siehe Wiederherstellungsplan")

    # ---- Zugangskonfiguration ----
    inhalt_pfad = os.path.join(ziel, "inhalt.json")
    if os.path.exists(inhalt_pfad):
        try:
            with open(inhalt_pfad, encoding="utf-8") as f:
                angaben = json.load(f)
            gesetzt = angaben.get("umgebungsvariablen_gesetzt") or []
            fehlt = angaben.get("umgebungsvariablen_nicht_gesetzt") or []
            pruefung("Liste der nötigen Zugangskonfiguration vorhanden", True,
                     f"{len(gesetzt)} gesetzt, {len(fehlt)} nicht gesetzt – "
                     "nur die Namen, keine Werte")
        except (OSError, ValueError):
            pruefung("Liste der nötigen Zugangskonfiguration vorhanden", False)
    else:
        pruefung("Liste der nötigen Zugangskonfiguration vorhanden", False,
                 "inhalt.json fehlt")

    bestanden = sum(1 for _, ok, _ in bericht["pruefungen"] if ok)
    bericht["meldungen"].append(
        f"{bestanden} von {len(bericht['pruefungen'])} Prüfungen bestanden."
    )
    if not bericht["erfolg"]:
        bericht["meldungen"].append(
            "Mindestens eine Prüfung ist nicht bestanden – die Sicherung ist "
            "so nicht brauchbar."
        )
    return bericht


def _sicher_auspacken(paket, ziel):
    """Packt aus, ohne dass ein Eintrag aus dem Zielordner ausbrechen kann."""
    ziel_echt = os.path.realpath(ziel)
    for mitglied in paket.getmembers():
        pfad = os.path.realpath(os.path.join(ziel, mitglied.name))
        if not (pfad == ziel_echt or pfad.startswith(ziel_echt + os.sep)):
            raise RuntimeError(f"Eintrag zeigt aus dem Zielordner heraus: {mitglied.name}")
        if mitglied.issym() or mitglied.islnk():
            continue
    paket.extractall(ziel)


def pruefstand_aufraeumen(kennung=None):
    if kennung:
        shutil.rmtree(os.path.join(PRUEFSTAND, kennung), ignore_errors=True)
        return
    shutil.rmtree(PRUEFSTAND, ignore_errors=True)
    os.makedirs(PRUEFSTAND, exist_ok=True)


# ---------------------------------------------------------------- Schlüsselsicherung

# Von der Anwendung beim Start eingetragen: {"name", "pfad", "beschreibung", "benoetigt": Funktion}
SCHLUESSEL_QUELLEN = []
PERSONAL_LESETEST = None      # von der Anwendung gesetzt: Funktion, die einen verschlüsselten Vergütungswert entschlüsseln muss


def schluessel_quellen_setzen(quellen):
    SCHLUESSEL_QUELLEN[:] = list(quellen)


def _fingerabdruck(pfad):
    """Kurzer Fingerabdruck zum Wiedererkennen (nicht umkehrbar, verrät den Schlüssel nicht)."""
    try:
        with open(pfad, "rb") as f:
            return hashlib.sha256(f.read().strip()).hexdigest()[:8]
    except OSError:
        return ""


def schluessel_zustand(geschuetzte_inhalte=None):
    """Welche Schlüssel für eine vollständige Wiederherstellung nötig sind und ob sie da sind.

    ``kritisch`` = ein Schlüssel wird gebraucht (es gibt Daten, die davon abhängen), die Datei fehlt aber.
    Es wird nie ein Schlüssel neu angelegt, wenn dadurch vorhandene Daten unlesbar würden."""
    erg = []
    for q in SCHLUESSEL_QUELLEN:
        try:
            noetig = bool(q["benoetigt"]()) if callable(q.get("benoetigt")) else True
        except Exception:
            noetig = True            # im Zweifel als nötig behandeln
        kopie = (geschuetzte_inhalte or {}).get(q["pfad"])
        vorhanden = kopie is not None or os.path.isfile(q["pfad"])
        fingerabdruck = (hashlib.sha256(kopie.strip()).hexdigest()[:8] if kopie is not None
                         else _fingerabdruck(q["pfad"]) if vorhanden else "")
        erg.append({"name": q["name"], "beschreibung": q.get("beschreibung", ""), "benoetigt": noetig, "vorhanden": vorhanden,
                    "kritisch": noetig and not vorhanden, "fingerabdruck": fingerabdruck})
    return erg


def schluessel_kritisch():
    """Meldungen für fehlende, aber nötige Schlüssel (leer, wenn alles in Ordnung ist)."""
    return [f"Der Schlüssel „{z['name']}“ fehlt, obwohl Daten davon abhängen ({z['beschreibung']}). Diese Daten sind ohne ihn nicht lesbar. "
            "Bitte den getrennt gesicherten Schlüssel an seinen Platz zurücklegen. Es wird kein neuer Schlüssel angelegt."
            for z in schluessel_zustand() if z["kritisch"]]


def schluessel_sicherung(kennwort, schluessel_pfade=None, geschuetzte_inhalte=None):
    """Die Schlüsseldateien, verschlüsselt, als eigenes Paket.

    Getrennt von den Datensicherungen – damit ein gestohlenes Datenpaket nicht gleich den Schlüssel mitbringt.
    Ohne ``schluessel_pfade`` werden alle eingetragenen Schlüssel (``SCHLUESSEL_QUELLEN``) gesichert.
    Das Paket enthält zusätzlich eine Wiederherstellungsliste (Namen, Fingerabdrücke, Namen der nötigen Umgebungsvariablen – keine Werte).
    """
    grund = geheimnisse.schwaches_geheimnis(kennwort, geheimnisse.MIN_DOWNLOAD)
    if grund:
        raise ValueError(f"Das Kennwort für die Datei ist zu schwach: {grund}. "
                         f"Bitte mindestens {geheimnisse.MIN_DOWNLOAD} Zeichen, "
                         "am besten mehrere zufällige Wörter.")
    pfade = list(schluessel_pfade) if schluessel_pfade else [q["pfad"] for q in SCHLUESSEL_QUELLEN]
    puffer = io.BytesIO()
    gefunden = []
    with tarfile.open(fileobj=puffer, mode="w:gz") as paket:
        for pfad in pfade:
            kopie = (geschuetzte_inhalte or {}).get(pfad)
            if kopie is not None:
                # Root hat diese wenigen Server-Konfigurationsdateien nur
                # für die Sicherung über eine anonyme Pipe geliefert.
                # Keine Klartextkopie auf Platte, keine Rechteänderung.
                info = tarfile.TarInfo(os.path.basename(pfad))
                info.mode = 0o600
                info.size = len(kopie)
                info.mtime = int(time.time())
                paket.addfile(info, io.BytesIO(kopie))
                gefunden.append(os.path.basename(pfad))
            elif os.path.exists(pfad):
                paket.add(pfad, arcname=os.path.basename(pfad))
                gefunden.append(os.path.basename(pfad))
        if gefunden:
            liste = ["OPA PETERS – Wiederherstellung der Schlüssel", "",
                     "Dieses Paket enthält die Schlüssel, die in den normalen Datensicherungen absichtlich fehlen.",
                     "Nach einer Wiederherstellung: Datenbank zurückspielen, dann die Dateien dieses Pakets an ihren Platz legen (Rechte 600), dann das Programm starten.",
                     "", "Enthaltene Schlüssel (Fingerabdruck = erste 8 Zeichen eines Hashwerts, zum Wiedererkennen):"]
            for z in schluessel_zustand(geschuetzte_inhalte):
                liste.append(f"- {z['name']}: {'enthalten' if z['vorhanden'] else 'NICHT VORHANDEN'}"
                             f"{' (' + z['fingerabdruck'] + ')' if z['fingerabdruck'] else ''} – {z['beschreibung']}")
            liste += ["", "Nötige Umgebungsvariablen (nur Namen – die Werte müssen auf dem Server neu eingetragen werden):"]
            liste += [f"- {n}" for n in sorted(ERWARTETE_VARIABLEN)]
            liste += ["", "Dieses Paket und sein Kennwort getrennt voneinander und getrennt von den Datensicherungen aufbewahren."]
            roh = ("\n".join(liste) + "\n").encode("utf-8")
            info = tarfile.TarInfo("WIEDERHERSTELLUNG.txt")
            info.size = len(roh)
            info.mtime = int(time.time())
            paket.addfile(info, io.BytesIO(roh))
    if not gefunden:
        raise ValueError("Es gibt noch keine Schlüsseldatei zum Sichern.")
    stempel = datetime.now().strftime("%Y-%m-%d")
    return (
        verschluesseln(puffer.getvalue(), kennwort),
        f"opa-peters-schluessel_{stempel}.tar.gz.verschluesselt",
        gefunden,
    )


def schluessel_zurueckspielen(daten, kennwort, ziel_ordner_je_name, ueberschreiben=False):
    """Spielt ein Schlüsselpaket zurück. ``ziel_ordner_je_name``: {Dateiname: Zielpfad}. Überschreibt nie eine vorhandene, abweichende Datei
    (sonst würden vorhandene Daten unlesbar), außer ``ueberschreiben`` ist ausdrücklich gesetzt."""
    klar = entschluesseln(daten, kennwort)
    gelegt = []
    with tarfile.open(fileobj=io.BytesIO(klar), mode="r:gz") as paket:
        for m in paket.getmembers():
            if not m.isfile() or m.name not in ziel_ordner_je_name:
                continue
            roh = paket.extractfile(m).read()
            ziel = ziel_ordner_je_name[m.name]
            if os.path.exists(ziel):
                with open(ziel, "rb") as f:
                    if f.read().strip() == roh.strip():
                        continue
                if not ueberschreiben:
                    raise ValueError(f"Die Schlüsseldatei {m.name} existiert bereits und weicht ab. Aus Sicherheitsgründen wird sie nicht überschrieben.")
            fd = os.open(ziel, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(roh)
            gelegt.append(m.name)
    return gelegt


# ---------------------------------------------------------------- Nachtlauf

def nachtlauf_starten():
    """Tägliche Sicherung im Hintergrund, einmal nachts.

    Läuft im Programm selbst, damit kein Cron-Dienst eingerichtet werden muss.
    Wird das Programm neu gestartet, wird eine versäumte Sicherung beim
    nächsten Durchlauf nachgeholt – geprüft wird nicht die Uhrzeit allein,
    sondern ob es heute schon eine gab.
    """

    def schleife():
        while True:
            try:
                if _heute_faellig():
                    erzeugen(art="automatisch", durch="Nachtlauf")
            except Exception:
                pass
            time.sleep(600)

    threading.Thread(target=schleife, name="sicherung", daemon=True).start()


def _heute_faellig():
    jetzt = datetime.now()
    if jetzt.hour < STUNDE:
        return False
    erfolgreiche = liste(nur_erfolgreiche=True)
    if not erfolgreiche:
        return True
    letzte = erfolgreiche[0].get("zeit", "")
    return str(letzte)[:10] < jetzt.strftime("%Y-%m-%d")


def naechster_lauf():
    jetzt = datetime.now()
    heute = jetzt.replace(hour=STUNDE, minute=0, second=0, microsecond=0)
    return heute if jetzt < heute else heute + timedelta(days=1)

