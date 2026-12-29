#!/usr/bin/env python3
# Internes Bestellsystem ohne Preise
# Start: python app.py, dann http://localhost:8000 öffnen

import os
import time
if hasattr(time, "tzset"):          # der Server läuft in Weltzeit; alle Uhrzeiten der Zentrale sind deutsche Zeit
    os.environ["TZ"] = "Europe/Berlin"
    time.tzset()
import re
import csv
import io
import html
import uuid
import json
import hmac
import base64
import hashlib
import sqlite3
import smtplib
import threading
import calendar
from datetime import datetime, date, timedelta
from email.message import EmailMessage
from http import cookies
from contextlib import contextmanager
from urllib.parse import parse_qs, urlparse, quote, quote_plus, urlencode, unquote
import buchhaltung as bh
import kundenbestellungen as kb
import datenbank as dbk          # AP02: Verbindungen, WAL, Transaktionen
import sicherheit as sich        # AP02: Sitzungen, PINs, CSRF, 2FA, Geräte
import mandanten as mand         # AP02: Unternehmen
import sicherung as sic          # AP02: Datensicherung
import geheimnisse                # AP02: Prüfung schwacher Zugangswerte
import verwaltung_sicherheit as vws  # AP02: die neuen Verwaltungsseiten
import stammdaten as stam  # AP04: Einheiten, Lieferanten, Einkaufspreise
import verwaltung_stammdaten as vst  # AP04: Artikel- und Lieferantenseiten
import bestellwesen as bw  # AP05: PIN, Tagesmarkierung, Doppelschutz, Einkaufslisten
import verwaltung_bestellungen as vbw  # AP05: Seiten der internen Bestellungen
import onlineshop as ops  # AP06: Produkte, Preise, Termine, Reservierung, Bestellung des öffentlichen Shops
import verwaltung_onlineshop as vos  # AP06: Verwaltungsseiten des Shops
import auftraege as aut  # AP07: Kundenauftragsverwaltung (Logik)
import mailbasis as mab  # AP07: E-Mail- und Dokumentgrundlage
import kalkulation as kalk  # AP09: Rezepte, Neuberechnung, Preisvorschläge
import inventur as invm  # AP09: Inventur festschreiben, Prüfung vor dem Abschluss
import rechnungen as rg  # AP09: Lieferantenrechnungen lesen und prüfen
import verwaltung_ap09 as vap  # AP09: Seiten Rechnungen, Preisauswirkungen
import verwaltung_ap10 as vap10  # AP10: Seiten der Buchhaltung (Zuordnung, fehlende Belege, Steuerberaterexport)
import belegabgleich as bga  # AP10
import verwaltung_auftraege as vau  # AP07: Seiten der Auftragsverwaltung
import suchhilfe as such  # durchsuchbare Auswahlfelder (static/suche.js)
import navigation as nav8  # die acht Hauptbereiche der Verwaltung
import push_schluessel as psl  # Push: Prüfung des Schlüsselpaars (ändert nichts)
import produktion as prod  # AP08: automatische Produktionsplanung (Logik)
import verwaltung_produktion as vpr  # AP08: Seiten Produktion und Unternehmenskalender
import shop_oeffentlich as sho  # AP06: öffentliche Seiten und Schnittstellen des Shops
import mitarbeiter as mit  # AP05-Nachbesserung: dauerhafte Personenkennung (Grundlage für AP07/AP11)
import personal as per  # AP11: Stammdaten, Vergütungsverlauf (verschlüsselt), Abwesenheiten, Urlaub
import zeiterfassung as zt  # AP11: Zeiterfassung am Standortgerät, Freigaben, Änderungsverlauf
import lohnvorbereitung as lvb  # AP11: Arbeitszeitkonto, Lohnvorbereitung, Personalexport, Aufgabenstatistik
import verwaltung_ap11 as vap11  # AP11: Seiten der Personalverwaltung
import benachrichtigungen as bn  # AP12: Benachrichtigungszentrale, Push je Person
import zugriffsstandorte as zugs  # AP13: Standortzuordnung persönlicher Konten
import suche_global as sg  # AP12: globale Suche (Index, Rechte, Anzeige live aus der Quelle)
import verwaltung_ap12 as vap12  # AP12: Seiten der Zentrale, Einstellungen, Geräte, Suche
import verwaltung_system as vsys  # AP13: Version und Aktualisierungswunsch der Entwicklungsinstanz
import verwaltung_mailkonten as vmk  # Mailkonten: welches Konto wofür
import bestellabgleich as abg  # Bestellabgleich mit der Webseite: nichts geht nach Ausfällen verloren
import verwaltung_bestellabgleich as vabg  # Seite „Bestellungen abgleichen“
import ressourcen as ress  # Serverstabilität: eine schwere Arbeit zur Zeit, Wächter, Gesundheit
from difflib import SequenceMatcher
from email.parser import BytesParser
from email.policy import default as email_policy
from email.utils import parseaddr
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Vercel ist serverless: Schreibzugriff ist dort nur unter /tmp zuverlässig möglich.
# Lokal bleibt alles im Projektordner, damit die Mac-Version weiter funktioniert.
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
DATA_DIR = os.environ.get("DATA_DIR") or ("/tmp/opa-peters-bestellsystem" if IS_VERCEL else BASE_DIR)
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH = os.path.join(DATA_DIR, "bestellsystem.db")
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
ORDER_DIR = os.path.join(DATA_DIR, "orders")
ORDER_IMAGE_DIR = os.path.join(DATA_DIR, "order_images")
TIME_EXPORT_DIR = os.path.join(DATA_DIR, "time_exports")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
BH_DB_PATH = os.path.join(DATA_DIR, "buchhaltung", "buchhaltung.db")  # AP02: für Sicherung und Mandanten

# AP02, Festlegung FB5: Testbetrieb. Dieselbe Software, eigenes
# Datenverzeichnis, eigener Port – aber ohne Mailversand, ohne Push und ohne
# die produktiven Schnittstellen. Eingeschaltet über TEST_MODUS=1.
TEST_MODUS = os.environ.get("TEST_MODUS", "").strip() == "1"

# Startdaten beim ersten Serverless-Start nach /tmp kopieren.
for _name in ["bestellsystem.db", "settings.json"]:
    _src = os.path.join(BASE_DIR, _name)
    _dst = os.path.join(DATA_DIR, _name)
    if not os.path.exists(_dst) and os.path.exists(_src):
        try:
            import shutil
            shutil.copy2(_src, _dst)
        except Exception:
            pass
# AP02 Nachbesserung: es gibt KEINEN Standard-PIN mehr. Ohne ausdrücklich
# eingerichteten Zugang ist die Verwaltung gesperrt, und es gibt nur noch die
# geführte Ersteinrichtung.
#
#   NOTZUGANG_PIN   ausdrücklich eingerichteter Notfallzugang. Stark
#                   eingeschränkte Rechte, jede Nutzung wird protokolliert.
#   ADMIN_PIN       der alte Name, wird weiter anerkannt und wie NOTZUGANG_PIN
#                   behandelt, damit niemand nach dem Einspielen draußen steht.
NOTZUGANG_PIN = (os.environ.get("NOTZUGANG_PIN") or os.environ.get("ADMIN_PIN") or "").strip()
NOTZUGANG_MINDESTLAENGE = geheimnisse.MIN_NOTFALL
ADMIN_PIN = NOTZUGANG_PIN  # alter Name, für den vorhandenen Code

# Die ausdrücklich konfigurierte öffentliche Adresse dieses Servers. Nur mit ihr
# wird bei ändernden Anfragen die Herkunft verglichen (CSRF-Schutz, siehe
# sicherheit.csrf_pruefen). Nichts davon wird aus Anfrage-Köpfen abgeleitet.
OEFFENTLICHE_ADRESSE_EINGABE = (os.environ.get("PUBLIC_BASE_URL") or "").strip()
OEFFENTLICHE_ADRESSE = sich.herkunft_von_adresse(OEFFENTLICHE_ADRESSE_EINGABE)

# Welche Rechte der Notfallzugang bekommt: nur das, was zum Aufräumen nötig
# ist. Kein Zugriff auf Geschäftsdaten, keine Umgehung der Rollen.
ALTE_PERSONALSEITEN = {       # AP11: alte Adresse -> neue Seite
    "/admin/time": "/admin/personal/zeiten", "/admin/employees": "/admin/personal", "/admin/task-report": "/admin/personal/statistik",
    "/admin/time/export": "/admin/personal/export", "/admin/time/create": "/admin/personal/zeiten", "/admin/time/settings": "/admin/personal/zeiten",
    "/admin/time/update": "/admin/personal/zeiten", "/admin/time/delete": "/admin/personal/zeiten",
}
ALTE_PERSONALAKTIONEN = {"/admin/employees", "/admin/time/create", "/admin/time/settings", "/admin/time/update", "/admin/time/delete"}

NOTZUGANG_RECHTE = {
    "benutzer.verwalten",    # Konten wieder in Ordnung bringen
    "sicherung.verwalten",   # an die Datensicherung kommen
    "geraete.verwalten",     # ein abhandengekommenes Tablet sperren
}


def _app_secret_lesen():
    """Der Schlüssel für Cookies und Merkmale.

    Vorher war der Vorgabewert aus der Admin-PIN abgeleitet – damit war er
    erratbar. Jetzt: entweder aus der Umgebung, oder einmalig zufällig erzeugt
    und in einer Datei neben den Daten abgelegt, die nur der Dienst lesen darf.
    """
    aus_umgebung = (os.environ.get("APP_SECRET") or "").strip()
    if aus_umgebung:
        return aus_umgebung
    pfad = os.path.join(DATA_DIR, "app_secret")
    try:
        if os.path.exists(pfad):
            with open(pfad, "r", encoding="utf-8") as f:
                vorhanden = f.read().strip()
            if vorhanden:
                return vorhanden
        import secrets as _secrets
        neu = _secrets.token_urlsafe(48)
        alte_maske = os.umask(0o077)
        try:
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(pfad, "w", encoding="utf-8") as f:
                f.write(neu)
        finally:
            os.umask(alte_maske)
        return neu
    except OSError:
        # Letzter Ausweg: ein Wert nur für diesen Lauf. Sitzungen gelten dann
        # nach einem Neustart nicht mehr – unschön, aber sicher.
        import secrets as _secrets
        return _secrets.token_urlsafe(48)


APP_SECRET = _app_secret_lesen()
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(ORDER_DIR, exist_ok=True)
os.makedirs(ORDER_IMAGE_DIR, exist_ok=True)
os.makedirs(TIME_EXPORT_DIR, exist_ok=True)

BUYER_ACCOUNTS = [
    {
        "key": "filialisten_eis",
        "label": "Filialisten Eis",
        "pin": os.environ.get("BUYER_PIN_FILIALISTEN_EIS", "1111"),
    },
    {
        "key": "filialisten_feine_kost",
        "label": "Filialisten Feine Kost",
        "pin": os.environ.get("BUYER_PIN_FILIALISTEN_FEINE_KOST", "2222"),
    },
    {
        "key": "produzenten",
        "label": "Produzenten",
        "pin": os.environ.get("BUYER_PIN_PRODUZENTEN", "3333"),
    },
    {
        "key": "boss",
        "label": "Boss",
        "pin": os.environ.get("BUYER_PIN_BOSS", "4444"),
    },
]
BUYER_BY_KEY = {x["key"]: x for x in BUYER_ACCOUNTS}
ALL_LOCATIONS_KEY = "all_locations"
NO_LOCATIONS_KEY = "no_locations"
DEFAULT_VISIBLE_TO = ALL_LOCATIONS_KEY
DEFAULT_CATEGORIES = ["Allgemein", "Eis", "Feine Kost", "Reinigung", "Verbrauchsmaterial"]
ACCESS_ROLES = [
    ("standard", "Standort"),
    ("b2b", "B2B Kunde"),
    ("order_only", "Nur Bestellungen"),
    ("time_only", "Nur Zeiterfassung"),
    ("manager", "Filialleitung"),
]
ACCESS_ROLE_KEYS = {key for key, _label in ACCESS_ROLES}

DEFAULT_SETTINGS = {
    "locations": [
        {"id": "filiale-1", "name": "Filiale 1", "password": ""},
        {"id": "filiale-2", "name": "Filiale 2", "password": ""},
        {"id": "filiale-3", "name": "Filiale 3", "password": ""},
        {"id": "zentrale", "name": "Zentrale", "password": ""},
    ],
    "order_email_to": "",
    "whatsapp_number": "",
    "central_email_hint": "zentrale@example.com",
    "admin_pin_hash": "",
    "time_export_email": "info@opapeters.de",
    "last_auto_time_export_month": "",
    "last_auto_time_export_status": "",
    "time_employees": [],
}

APP_NAME = "Opa Peters Bestellung"
APP_SHORT_NAME = "OP Bestellung"
THEME_COLOR = "#702E35"
ASSET_VERSION = "2026-12-29-shopregeln1"
BACKGROUND_COLOR = "#F8F5F0"
MAX_FORM_BYTES = 12 * 1024 * 1024
MAX_CART_DRAFT_BYTES = 220 * 1024
MAX_PUSH_SUBSCRIPTION_BYTES = 24 * 1024
MAX_IMAGE_BYTES = 6 * 1024 * 1024
MAX_ORDER_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_ORDER_QUANTITY = 9999
ORDERS_PRO_SEITE = 40  # AP05: Bestellungen je Seite in der Verwaltung

# AP02, Festlegung FB9: Lesen läuft ab jetzt parallel, Schreiben nicht.
# Begründung: viele Schreibvorgänge lesen die Einstellungen, ändern sie und
# schreiben sie zurück. Liefen zwei gleichzeitig, ginge die Änderung des
# einen verloren. Schreibvorgänge sind kurz und selten, Leseanfragen waren
# der Flaschenhals – deshalb werden nur die Schreibvorgänge nacheinander
# abgearbeitet.
SCHREIB_SPERRE = threading.RLock()
WEBSHOP_SPERRE_WARTEN = 5     # Sekunden; danach wird eine Webseiten-Bestellung zwischengespeichert statt zu warten
# Diese Adressen schreiben nur in die Buchhaltungsdatenbank, nicht in die
# Einstellungen, und können lange laufen (Belegabholung, Monatsexport).
# Sie laufen außerhalb der Sperre, abgesichert über Transaktionen.
SPERRE_AUSNAHMEN = ("/admin/buchhaltung/",)
BERLIN_TZ = ZoneInfo("Europe/Berlin") if ZoneInfo else None
COCKPIT_API_TOKEN = os.environ.get("COCKPIT_API_TOKEN", "").strip()
PRODUCTION_SECTIONS = {
    "backen": "Backen",
    "eisvitrinen": "Eisvitrinen",
    "eistorten": "Eistorten",
}


class Formular(dict):
    """Die gelesenen Formularfelder (wie bisher: je Name der erste Wert) – zusätzlich ``alle``: je Name alle Werte (AP09: mehrere Haken, mehrere Dateien)."""
    alle = None


class UploadedFile:
    def __init__(self, filename, content):
        self.filename = filename or ""
        self.content = content or b""


class RequestTooLarge(Exception):
    pass


def berlin_now():
    return datetime.now(BERLIN_TZ) if BERLIN_TZ else datetime.now()


EINRICHTUNG_PFAD = os.path.join(DATA_DIR, "ersteinrichtung.txt")


def einrichtungsschluessel_erzeugen():
    """Einmaliger Schlüssel für die Ersteinrichtung.

    Steht im Serverprotokoll und in einer Datei, die nur der Dienstbenutzer
    lesen darf. So kann niemand aus dem Netz das erste Konto anlegen.
    Gibt den Schlüssel zurück, oder "" wenn keiner gebraucht wird.
    """
    if sich.benutzer_anzahl() > 0:
        try:
            if os.path.exists(EINRICHTUNG_PFAD):
                os.remove(EINRICHTUNG_PFAD)
        except OSError:
            pass
        return ""
    import secrets as _secrets
    if os.path.exists(EINRICHTUNG_PFAD):
        try:
            with open(EINRICHTUNG_PFAD, "r", encoding="utf-8") as f:
                vorhanden = f.read().strip()
            if vorhanden:
                return vorhanden
        except OSError:
            pass
    schluessel = "-".join(_secrets.token_hex(3) for _ in range(4))
    alte_maske = os.umask(0o077)
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(EINRICHTUNG_PFAD, "w", encoding="utf-8") as f:
            f.write(schluessel + "\n")
    except OSError:
        pass
    finally:
        os.umask(alte_maske)
    return schluessel


def einrichtungsschluessel_stimmt(eingabe):
    eingabe = str(eingabe or "").strip().lower()
    if not eingabe or sich.benutzer_anzahl() > 0:
        return False
    try:
        with open(EINRICHTUNG_PFAD, "r", encoding="utf-8") as f:
            erwartet = f.read().strip().lower()
    except OSError:
        return False
    return bool(erwartet) and hmac.compare_digest(eingabe, erwartet)


def einrichtungsschluessel_verbrauchen():
    try:
        os.remove(EINRICHTUNG_PFAD)
    except OSError:
        pass


def notzugang_problem():
    """Warum der konfigurierte Notfallwert nicht taugt (leer = taugt oder fehlt).

    Genannt wird nur der Grund, nie der Wert.
    """
    if not NOTZUGANG_PIN:
        return ""
    return geheimnisse.schwaches_geheimnis(NOTZUGANG_PIN, NOTZUGANG_MINDESTLAENGE)


def notzugang_eingerichtet():
    """Ist ein Notfallzugang ausdrücklich eingerichtet **und** stark genug?

    Ein schwacher Wert wird nicht mit Warnung angenommen, sondern nicht
    verwendet: der Notfallzugang bleibt dann abgeschaltet.
    """
    return bool(NOTZUGANG_PIN) and not notzugang_problem()


def notzugang_hinweis():
    """Warum der Notfallzugang gerade nicht gilt – für die Anmeldeseite."""
    grund = notzugang_problem()
    if not grund:
        return ""
    return (f"Der Notfallzugang ist abgeschaltet: der eingerichtete Wert ist zu "
            f"schwach ({grund}). Verlangt sind mindestens {NOTZUGANG_MINDESTLAENGE} "
            "Zeichen, am besten mehrere zufällige Wörter.")


def hash_pin(pin):
    """Speichert eine PIN mit PBKDF2 (AP02, Befund S4).

    Vorher war es ein einfaches SHA-256 ohne Salz – aus so einem Wert ließ
    sich eine vierstellige PIN in Sekunden zurückrechnen.
    """
    return sich.hashen(str(pin or ""))


def verify_pin(pin, stored_hash):
    """Prüft eine PIN. Versteht auch die alten Formen aus dem Bestand.

    Gibt zusätzlich über ``verify_pin.veraltet`` zurück, ob der gespeicherte
    Wert erneuert werden sollte.
    """
    stored_hash = stored_hash or ""
    if not stored_hash:
        # Nichts hinterlegt: nur der ausdrücklich eingerichtete Notfallzugang
        # gilt. Ohne ihn ist der PIN-Weg geschlossen.
        if not notzugang_eingerichtet():
            verify_pin.veraltet = False
            return False
        stored_hash = sich.hashen(NOTZUGANG_PIN)
    richtig, veraltet = sich.pruefen(str(pin or ""), stored_hash)
    verify_pin.veraltet = veraltet
    return richtig


verify_pin.veraltet = False


def is_valid_hhmm(value):
    if not re.match(r"^\d{2}:\d{2}$", value or ""):
        return False
    try:
        hour, minute = [int(part) for part in value.split(":", 1)]
    except ValueError:
        return False
    return 0 <= hour <= 23 and minute in [0, 15, 30, 45]


def is_valid_clock_time(value):
    if not re.match(r"^\d{2}:\d{2}$", value or ""):
        return False
    try:
        hour, minute = [int(part) for part in value.split(":", 1)]
    except ValueError:
        return False
    return 0 <= hour <= 23 and 0 <= minute <= 59


def minutes_from_hhmm(value):
    if not is_valid_hhmm(value):
        return None
    hour, minute = [int(part) for part in value.split(":", 1)]
    return hour * 60 + minute


def minutes_from_clock_time(value):
    if not is_valid_clock_time(value):
        return None
    hour, minute = [int(part) for part in value.split(":", 1)]
    return hour * 60 + minute


def hhmm_from_minutes(minutes):
    minutes = max(0, min(23 * 60 + 45, int(minutes)))
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def load_settings():
    if not os.path.exists(SETTINGS_PATH):
        save_settings(DEFAULT_SETTINGS)
    with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    changed = False
    for key, value in DEFAULT_SETTINGS.items():
        if key not in data:
            data[key] = value
            changed = True
    # AP02 Nachbesserung: kein automatisch gesetzter PIN-Hash mehr. Ohne
    # eingerichteten Notfallzugang bleibt das Feld leer und der PIN-Weg zu.
    if data.get("admin_pin_hash") and not sich.ist_gehasht(data["admin_pin_hash"]):
        data["admin_pin_hash"] = sich.hashen(data["admin_pin_hash"])
        changed = True
    if str(data.get("time_export_email") or "").strip().lower() == "info@opapeters":
        # alter Standardwert ohne Endung – konnte nie zugestellt werden
        data["time_export_email"] = "info@opapeters.de"
        changed = True
    if changed:
        save_settings(data)
    return data


def save_settings(data):
    """Schreibt die Einstellungen unteilbar: erst daneben, dann umbenennen.

    Vorher konnte eine zweite gleichzeitige Anfrage die Datei halb
    beschrieben zurücklassen (AP02, Festlegung FB9).
    """
    dbk.datei_sicher_schreiben(
        SETTINGS_PATH, json.dumps(data, indent=2, ensure_ascii=False)
    )


def parse_decimal(value, default=0.0):
    text = str(value or "").strip().replace("€", "").replace(" ", "").replace(",", ".")
    if not text:
        return default
    try:
        return max(0.0, float(text))
    except ValueError:
        return default


def format_decimal(value, digits=2):
    number = float(value or 0)
    return f"{number:.{digits}f}".replace(".", ",")


def format_money(value):
    return f"{format_decimal(value, 2)} €"


def employee_settings_map():
    return {normalize_text_key(employee["name"]): employee for employee in get_time_employees(active_only=False)}


def employee_payroll_values(employee_name, minutes, employees_by_key=None):
    employees_by_key = employees_by_key if employees_by_key is not None else employee_settings_map()
    employee = employees_by_key.get(normalize_text_key(employee_name), {})
    hours = (minutes or 0) / 60
    max_hours = parse_decimal(employee.get("monthly_hours", 0))
    hourly_wage = parse_decimal(employee.get("hourly_wage", 0))
    overtime = max(0.0, hours - max_hours) if max_hours > 0 else 0.0
    salary = hours * hourly_wage
    return hours, overtime, salary


def normalize_time_employees(raw_employees):
    normalized = []
    seen = set()
    for item in raw_employees or []:
        name = str(item.get("name") if isinstance(item, dict) else item or "").strip()
        if not name:
            continue
        key = normalize_text_key(name)
        if key in seen:
            continue
        seen.add(key)
        active = bool(item.get("active", True)) if isinstance(item, dict) else True
        hourly_wage = parse_decimal(item.get("hourly_wage", 0) if isinstance(item, dict) else 0)
        monthly_hours = parse_decimal(item.get("monthly_hours", 0) if isinstance(item, dict) else 0)
        eintrag = {
            "name": name,
            "active": active,
            "hourly_wage": hourly_wage,
            "monthly_hours": monthly_hours,
        }
        if isinstance(item, dict):
            # Dauerhafte Kennung und Unternehmen bleiben erhalten, auch wenn die Seite die Liste neu aufbaut.
            eintrag["id"] = str(item.get("id") or "").strip() or mit.neue_id()
            eintrag["unternehmen_id"] = int(item.get("unternehmen_id") or 1)
        else:
            eintrag["id"] = mit.neue_id()
            eintrag["unternehmen_id"] = 1
        normalized.append(eintrag)
    return normalized


def get_time_employees(active_only=True):
    employees = normalize_time_employees(load_settings().get("time_employees", []))
    return [employee for employee in employees if employee.get("active") or not active_only]


def get_time_employee_names(active_only=True):
    return [employee["name"] for employee in get_time_employees(active_only=active_only)]


def save_time_employees(employees):
    settings = load_settings()
    settings["time_employees"] = normalize_time_employees(employees)
    save_settings(settings)


def make_location_id(name):
    base = normalize_text_key(name) or "standort"
    return base[:40] or "standort"


def normalize_min_stock_items(raw_items):
    normalized = []
    seen = set()
    for item in raw_items or []:
        if not isinstance(item, dict):
            continue
        product_id = str(item.get("product_id") or "").strip()
        if not product_id.isdigit() or product_id in seen:
            continue
        try:
            quantity = int(item.get("quantity") or 0)
        except (TypeError, ValueError):
            quantity = 0
        quantity = max(0, min(quantity, MAX_ORDER_QUANTITY))
        if quantity <= 0:
            continue
        seen.add(product_id)
        normalized.append({"product_id": product_id, "quantity": quantity})
    return normalized


def make_cockpit_item_id(prefix="item"):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def normalize_cockpit_tasks(raw_tasks):
    normalized = []
    seen = set()
    for item in raw_tasks or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        item_id = str(item.get("id") or "").strip() or make_cockpit_item_id("task")
        if item_id in seen:
            item_id = make_cockpit_item_id("task")
        seen.add(item_id)
        normalized.append({
            "id": item_id,
            "title": title[:180],
            "template": bool(item.get("template")),
            "active": bool(item.get("active", True)),
            "image_filename": os.path.basename(str(item.get("image_filename") or "").strip()),
        })
    return normalized


def normalize_cockpit_orders(raw_orders):
    normalized = []
    seen = set()
    for item in raw_orders or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        note = str(item.get("note") or "").strip()
        if not title and not note:
            continue
        item_id = str(item.get("id") or "").strip() or make_cockpit_item_id("order")
        if item_id in seen:
            item_id = make_cockpit_item_id("order")
        seen.add(item_id)
        normalized.append({
            "id": item_id,
            "title": title[:180] or "Bestellung",
            "note": note[:500],
            "pickup_date": str(item.get("pickup_date") or "").strip() if is_valid_iso_date(str(item.get("pickup_date") or "").strip()) else "",
            "active": bool(item.get("active", True)),
            "image_filename": os.path.basename(str(item.get("image_filename") or "").strip()),
        })
    return normalized


def normalize_cockpit_infos(raw_infos):
    normalized = []
    seen = set()
    for item in raw_infos or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        text = str(item.get("text") or item.get("note") or "").strip()
        if not title and not text:
            continue
        item_id = str(item.get("id") or "").strip() or make_cockpit_item_id("info")
        if item_id in seen:
            item_id = make_cockpit_item_id("info")
        seen.add(item_id)
        normalized.append({
            "id": item_id,
            "title": title[:180] or "Info",
            "text": text[:1200],
            "active": bool(item.get("active", True)),
            "image_filename": os.path.basename(str(item.get("image_filename") or "").strip()),
        })
    return normalized


def message_thread_key(location_id, recipient_name):
    return f"{normalize_text_key(location_id)}:{normalize_text_key(recipient_name)}"


def is_valid_iso_date(value):
    try:
        datetime.strptime(value or "", "%Y-%m-%d")
        return True
    except ValueError:
        return False


def normalize_production_jobs(raw_jobs):
    normalized = []
    seen = set()
    for item in raw_jobs or []:
        if not isinstance(item, dict):
            continue
        customer_name = str(item.get("customer_name") or item.get("name") or item.get("title") or "").strip()
        order_text = str(item.get("order_text") or item.get("what") or item.get("title") or "").strip()
        title = customer_name or order_text
        due_date = str(item.get("due_date") or "").strip()
        section = str(item.get("section") or "").strip().lower()
        note = str(item.get("note") or "").strip()
        if not title or section not in PRODUCTION_SECTIONS or not is_valid_iso_date(due_date):
            continue
        item_id = str(item.get("id") or "").strip() or make_cockpit_item_id("production")
        if item_id in seen:
            item_id = make_cockpit_item_id("production")
        seen.add(item_id)
        normalized.append({
            "id": item_id,
            "section": section,
            "title": title[:180],
            "customer_name": customer_name[:180],
            "order_text": order_text[:500],
            "due_date": due_date,
            "note": note[:500],
            "active": bool(item.get("active", True)),
            "source": str(item.get("source") or "admin").strip()[:40] or "admin",
            "image_filename": os.path.basename(str(item.get("image_filename") or "").strip()),
        })
    return sorted(normalized, key=lambda item: (item["due_date"], item["section"], item["title"].lower()))


def normalize_locations(raw_locations):
    normalized = []
    used_ids = set()
    for index, item in enumerate(raw_locations or []):
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
            password = str(item.get("password") or "")
            contact_name = str(item.get("contact_name") or "")
            role = str(item.get("role") or item.get("access_role") or "standard").strip()
            time_tracking_enabled = bool(item.get("time_tracking_enabled"))
            time_tracking_max_end = str(item.get("time_tracking_max_end") or "")
            min_stock_enabled = bool(item.get("min_stock_enabled"))
            min_stock_items = normalize_min_stock_items(item.get("min_stock_items", []))
            cockpit_tasks = normalize_cockpit_tasks(item.get("cockpit_tasks", []))
            cockpit_orders = normalize_cockpit_orders(item.get("cockpit_orders", []))
            cockpit_infos = normalize_cockpit_infos(item.get("cockpit_infos", []))
            production_jobs = normalize_production_jobs(item.get("production_jobs", []))
            if "full_assortment" in item:
                full_assortment = bool(item.get("full_assortment"))
            else:
                # Herstellung/Produktion sieht beim ersten Start automatisch das ganze Sortiment
                full_assortment = bool(re.search(r"herstell|produktion", normalize_text_key(name)))
            raw_id = str(item.get("id") or "").strip()
        else:
            name = str(item or "").strip()
            password = ""
            contact_name = ""
            role = "standard"
            time_tracking_enabled = False
            time_tracking_max_end = ""
            min_stock_enabled = False
            min_stock_items = []
            cockpit_tasks = []
            cockpit_orders = []
            cockpit_infos = []
            production_jobs = []
            full_assortment = bool(re.search(r"herstell|produktion", normalize_text_key(name)))
            raw_id = ""
        if not name:
            continue
        base_id = make_location_id(raw_id or name)
        location_id = base_id
        counter = 2
        while location_id in used_ids:
            location_id = f"{base_id}-{counter}"
            counter += 1
        used_ids.add(location_id)
        normalized.append({
            "id": location_id,
            "name": name,
            "password": password,
            "contact_name": contact_name,
            "role": role if role in ACCESS_ROLE_KEYS else "standard",
            "time_tracking_enabled": time_tracking_enabled,
            "time_tracking_max_end": time_tracking_max_end if is_valid_hhmm(time_tracking_max_end) else "",
            "min_stock_enabled": min_stock_enabled,
            "min_stock_items": min_stock_items,
            "full_assortment": full_assortment,
            "cockpit_tasks": cockpit_tasks,
            "cockpit_orders": cockpit_orders,
            "cockpit_infos": cockpit_infos,
            "production_jobs": production_jobs,
        })
    return normalized


def standort_passwoerter_hashen():
    """Stellt Standortpasswörter einmalig auf gehashte Werte um (Befund S1).

    Vorher standen sie im Klartext in settings.json und wurden im
    Adminformular sogar angezeigt. Die Umstellung läuft beim Programmstart,
    ändert nichts an den Passwörtern selbst und ist mehrfach ausführbar.

    Gibt zurück, wie viele Standorte umgestellt wurden.
    """
    settings = load_settings()
    standorte = settings.get("locations") or []
    umgestellt = 0
    for standort in standorte:
        if not isinstance(standort, dict):
            continue
        wert = str(standort.get("password") or "")
        if wert and not sich.ist_gehasht(wert):
            standort["password"] = sich.hashen(wert)
            umgestellt += 1
    if umgestellt:
        settings["locations"] = standorte
        save_settings(settings)
    return umgestellt


def standort_passwort_uebernehmen(eingabe, bisher=""):
    """Übernimmt ein Standort-Passwort aus einem Formular.

    * Feld leer gelassen -> der bisherige Wert bleibt. Das Feld zeigt den
      gespeicherten Wert nämlich nicht mehr an (Befund S1), leer heißt also
      „unverändert", nicht „löschen".
    * Etwas eingegeben -> wird gehasht gespeichert, nie im Klartext.
    """
    eingabe = str(eingabe or "").strip()
    if not eingabe:
        return str(bisher or "")
    if sich.ist_gehasht(eingabe):
        return eingabe
    return sich.hashen(eingabe)


def standort_passwort_pruefen(standort, eingabe):
    """Prüft das Standortpasswort.

    Ein Standort **ohne** gesetztes Passwort lässt niemanden mehr herein
    (Befund S2). Vorher genügte dort eine leere Eingabe.
    """
    gespeichert = str((standort or {}).get("password") or "")
    if not gespeichert:
        return False, "Für diesen Standort ist noch kein Passwort gesetzt. Bitte in der Verwaltung hinterlegen."
    if not str(eingabe or ""):
        return False, "Bitte das Standort-Passwort eingeben."
    richtig, veraltet = sich.pruefen(str(eingabe), gespeichert)
    if not richtig:
        return False, "Falscher Standort oder falsches Standort-Passwort."
    if veraltet:
        _standort_passwort_erneuern(standort.get("id"), str(eingabe))
    return True, ""


def _standort_passwort_erneuern(standort_id, klartext):
    settings = load_settings()
    for standort in settings.get("locations") or []:
        if isinstance(standort, dict) and standort.get("id") == standort_id:
            standort["password"] = sich.hashen(klartext)
            save_settings(settings)
            return


def get_locations():
    settings = load_settings()
    locations = normalize_locations(settings.get("locations", []))
    if not locations:
        locations = normalize_locations(DEFAULT_SETTINGS["locations"])
    return locations


def save_locations(locations):
    settings = load_settings()
    settings["locations"] = normalize_locations(locations)
    save_settings(settings)


def find_location(location_id):
    for location in get_locations():
        if location["id"] == location_id:
            return location
    return None


def location_ids():
    return [location["id"] for location in get_locations()]


def location_label(location_id):
    location = find_location(location_id)
    return location["name"] if location else (location_id or "")


def is_production_location(location):
    key = normalize_text_key((location or {}).get("id") or "")
    name = normalize_text_key((location or {}).get("name") or "")
    return key == "produktion" or name == "produktion"


def is_schwarzenbek_location(location):
    key = normalize_text_key((location or {}).get("id") or "")
    name = normalize_text_key((location or {}).get("name") or "")
    variants = {"schwarzenbek", "schwarzenbeck", "schwareznbek", "schwareznbeck"}
    return key in variants or name in variants


def current_workweek(offset=0):
    today = berlin_now().date() + timedelta(days=offset * 7)
    monday = today - timedelta(days=today.weekday())
    return [monday + timedelta(days=offset) for offset in range(5)]


def production_jobs_from_all_locations():
    jobs = []
    for location in get_locations():
        jobs.extend(normalize_production_jobs(location.get("production_jobs", [])))
    return jobs


def find_production_job_owner(job_id):
    job_id = str(job_id or "").strip()
    if not job_id:
        return None
    for location in get_locations():
        if any(job["id"] == job_id for job in normalize_production_jobs(location.get("production_jobs", []))):
            return location
    return None


def alt_produktionsjobs_fuer_uebernahme():
    """Alle Einträge des alten Produktionsplans mit Zustand – nur lesend, für die Übernahme in die neue Produktionsübersicht (AP08)."""
    erg = []
    for location in get_locations():
        jobs = normalize_production_jobs(location.get("production_jobs", []))
        if not jobs:
            continue
        zustaende = get_cockpit_state_details(location["id"])
        for job in jobs:
            info = zustaende.get(("production_job", job["id"]), {})
            erg.append({"standort_id": location["id"], "standort": location.get("name") or location["id"], "job": job,
                        "state": info.get("state", "open"), "completed_by": info.get("completed_by", ""), "updated_at": info.get("updated_at", "")})
    return erg


def produktion_manuelle_arten(standort_id):
    """Welche Bereiche manuell angelegter Produktionsaufgaben ein Standort sieht (wie im alten Produktionsplan)."""
    location = find_location(standort_id) if standort_id else None
    if not location:
        return set()
    if is_production_location(location):
        return {"torte", "vitrine", "backen"}
    if is_schwarzenbek_location(location):
        return {"torte", "vitrine"}
    return set()


def ohne_uebernommene_jobs(jobs):
    """Aufträge des alten Plans, die schon in der neuen Produktionsübersicht geführt werden, werden im alten Cockpit nicht doppelt gezeigt."""
    verknuepft = prod.alt_verknuepfte_ids()
    return [job for job in jobs if job["id"] not in verknuepft]


def location_labels_from_keys(keys):
    ids = location_ids()
    if not keys or ALL_LOCATIONS_KEY in keys:
        return "Alle Standorte"
    known = [location_label(key) for key in keys if key in ids]
    return ", ".join(known) if known else "Alle Standorte"


def db():
    """Eine Verbindung je Anfrage, mit WAL und Wartezeit bei Sperren (AP02)."""
    return dbk.verbinden(DB_PATH)


def table_columns(con, table_name):
    return [row[1] for row in con.execute(f"PRAGMA table_info({table_name})").fetchall()]


def add_column_if_missing(con, table_name, column_name, sql_definition):
    if column_name not in table_columns(con, table_name):
        con.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {sql_definition}")


def category_key(name):
    return normalize_text_key(name or "Allgemein") or "allgemein"


def category_exists_in_products(con, category_name):
    rows = con.execute("SELECT category FROM products WHERE deleted_at IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
    return any(product_has_category(row["category"], category_name) for row in rows)


def sync_category_metadata(con):
    now = datetime.now().isoformat(timespec="seconds")
    rows = con.execute("SELECT id, name, category_key, deleted_at FROM categories WHERE unternehmen_id=? ORDER BY id", (unternehmen_jetzt(),)).fetchall()
    seen_live = {}
    for row in rows:
        key = category_key(row["name"])
        if row["category_key"] != key:
            con.execute("UPDATE categories SET category_key=? WHERE id=?", (key, row["id"]))
        if row["deleted_at"]:
            continue
        if key in seen_live:
            con.execute("UPDATE categories SET active=0, deleted_at=? WHERE id=?", (now, row["id"]))
            continue
        seen_live[key] = row["name"]


def ensure_category_in_connection(con, name, active=1):
    clean_name = (name or "Allgemein").strip() or "Allgemein"
    key = category_key(clean_name)
    now = datetime.now().isoformat(timespec="seconds")
    row = con.execute("SELECT * FROM categories WHERE category_key=? AND unternehmen_id=? ORDER BY deleted_at IS NULL DESC, id LIMIT 1", (key, unternehmen_jetzt())).fetchone()
    if row:
        con.execute(
            "UPDATE categories SET name=?, active=?, deleted_at=NULL WHERE id=? AND unternehmen_id=?",
            (row["name"] or clean_name, active, row["id"], unternehmen_jetzt()),
        )
        return row["name"] or clean_name
    con.execute(
        "INSERT INTO categories (name, category_key, active, created_at, deleted_at, unternehmen_id) VALUES (?, ?, ?, ?, NULL, ?)",
        (clean_name, key, active, now, unternehmen_jetzt()),
    )
    return clean_name


def category_was_deleted(con, name):
    row = con.execute("SELECT deleted_at FROM categories WHERE category_key=? AND unternehmen_id=? ORDER BY id LIMIT 1", (category_key(name), unternehmen_jetzt())).fetchone()
    return bool(row and row["deleted_at"])


def init_db():
    con = db()
    cur = con.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            package_size TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Allgemein',
            source TEXT NOT NULL,
            visible_to TEXT NOT NULL DEFAULT '',
            image_filename TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            unternehmen_id INTEGER NOT NULL DEFAULT 1
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            category_key TEXT,
            active INTEGER NOT NULL DEFAULT 1,
            deleted_at TEXT,
            created_at TEXT NOT NULL,
            unternehmen_id INTEGER NOT NULL DEFAULT 1
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_number TEXT NOT NULL,
            location TEXT NOT NULL,
            ordered_by TEXT NOT NULL,
            buyer_group TEXT,
            note TEXT,
            pdf_filename TEXT NOT NULL,
            pdf_data BLOB,
            order_image_filename TEXT,
            completed_at TEXT,
            created_at TEXT NOT NULL
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            package_size TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Allgemein',
            source TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            completed_at TEXT,
            deleted_at TEXT,
            FOREIGN KEY(order_id) REFERENCES orders(id)
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS cart_drafts (
            location_id TEXT PRIMARY KEY,
            cart_json TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS cockpit_item_states (
            location_id TEXT NOT NULL,
            item_type TEXT NOT NULL,
            item_id TEXT NOT NULL,
            state TEXT NOT NULL,
            completed_by TEXT,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(location_id, item_type, item_id)
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS time_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            location_id TEXT NOT NULL,
            location_name TEXT NOT NULL,
            employee_name TEXT NOT NULL,
            work_location TEXT NOT NULL,
            work_date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            duration_minutes INTEGER NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT,
            edited INTEGER NOT NULL DEFAULT 0
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS time_export_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            export_month TEXT NOT NULL,
            filename TEXT,
            sent_to TEXT,
            status TEXT NOT NULL,
            message TEXT,
            auto INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS push_subscriptions (
            endpoint TEXT PRIMARY KEY,
            subscription_json TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            user_agent TEXT,
            owner TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS pdf_files (
            filename TEXT PRIMARY KEY,
            pdf_data BLOB NOT NULL,
            created_at TEXT NOT NULL
        )
    """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS cockpit_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            location_id TEXT NOT NULL,
            location_name TEXT NOT NULL,
            recipient_name TEXT NOT NULL,
            sender_role TEXT NOT NULL,
            sender_name TEXT NOT NULL,
            message TEXT NOT NULL,
            read_by_admin_at TEXT,
            read_by_location_at TEXT,
            created_at TEXT NOT NULL
        )
    """
    )

    # Migration für ältere ZIP-Versionen / bestehende lokale Datenbanken
    add_column_if_missing(con, "products", "category", "TEXT NOT NULL DEFAULT 'Allgemein'")
    add_column_if_missing(con, "products", "visible_to", f"TEXT NOT NULL DEFAULT '{DEFAULT_VISIBLE_TO}'")
    add_column_if_missing(con, "products", "deleted_at", "TEXT")
    add_column_if_missing(con, "categories", "category_key", "TEXT")
    add_column_if_missing(con, "categories", "deleted_at", "TEXT")
    add_column_if_missing(con, "orders", "buyer_group", "TEXT")
    add_column_if_missing(con, "orders", "order_image_filename", "TEXT")
    add_column_if_missing(con, "orders", "pdf_data", "BLOB")
    add_column_if_missing(con, "orders", "completed_at", "TEXT")
    add_column_if_missing(con, "order_items", "category", "TEXT NOT NULL DEFAULT 'Allgemein'")
    add_column_if_missing(con, "order_items", "completed_at", "TEXT")
    add_column_if_missing(con, "order_items", "deleted_at", "TEXT")
    add_column_if_missing(con, "cockpit_item_states", "completed_by", "TEXT")
    add_column_if_missing(con, "cockpit_item_states", "mitarbeiter_id", "TEXT")     # AP07 §12: dauerhafte Personenkennung
    add_column_if_missing(con, "cockpit_item_states", "erledigt_iso", "TEXT")
    # AP05-Nachbesserung: Warenkorb-Zwischenspeicher eindeutig je Unternehmen UND Standort (+ Versionszähler).
    # Die alte Tabelle bleibt unverändert bestehen (Rückrollen); ihre Einträge werden einmalig übernommen.
    con.execute("""CREATE TABLE IF NOT EXISTS cart_drafts_v2 (
        unternehmen_id INTEGER NOT NULL, location_id TEXT NOT NULL, cart_json TEXT NOT NULL,
        updated_at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY (unternehmen_id, location_id))""")
    add_column_if_missing(con, "time_entries", "updated_at", "TEXT")
    add_column_if_missing(con, "time_entries", "edited", "INTEGER NOT NULL DEFAULT 0")
    add_column_if_missing(con, "cockpit_messages", "read_by_admin_at", "TEXT")
    add_column_if_missing(con, "cockpit_messages", "read_by_location_at", "TEXT")

    cur.execute("UPDATE products SET category='Allgemein' WHERE category IS NULL OR TRIM(category)=''")
    cur.execute("UPDATE products SET visible_to=? WHERE visible_to IS NULL OR TRIM(visible_to)=''", (DEFAULT_VISIBLE_TO,))
    cur.execute("UPDATE order_items SET category='Allgemein' WHERE category IS NULL OR TRIM(category)=''")
    sync_category_metadata(con)

    now = datetime.now().isoformat(timespec="seconds")
    for category_name in DEFAULT_CATEGORIES:
        if category_key(category_name) == category_key("Allgemein") or not category_was_deleted(con, category_name):
            ensure_category_in_connection(con, category_name, active=1)
    for row in cur.execute("SELECT DISTINCT category FROM products WHERE deleted_at IS NULL AND unternehmen_id=? AND category IS NOT NULL AND TRIM(category) != ''", (unternehmen_jetzt(),)).fetchall():
        for category_name in split_categories(row[0]):
            if not category_was_deleted(con, category_name):
                ensure_category_in_connection(con, category_name, active=1)
    sync_category_metadata(con)
    try:
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_categories_live_key ON categories(category_key) WHERE deleted_at IS NULL")
    except sqlite3.IntegrityError:
        sync_category_metadata(con)
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_categories_live_key ON categories(category_key) WHERE deleted_at IS NULL")
    con.commit()
    con.close()


    # Bereich fuer Kundenbestellungen vorbereiten. Steht hier, damit jeder
    # Einstiegspunkt ihn bekommt, auch die Vercel-Variante.
    kb.init(DB_PATH)
    kb.init_ansicht(admin_kopf=admin_kopf, admin_meldungen=admin_meldungen)

def seed_demo_products():
    con = db()
    count = con.execute("SELECT COUNT(*) FROM products WHERE deleted_at IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchone()[0]
    if count == 0:
        now = datetime.now().isoformat(timespec="seconds")
        demo = [
            ("Kaffeebecher", "Karton à 100 Stück", "Verbrauchsmaterial", "Großhandel A", DEFAULT_VISIBLE_TO, None, now),
            ("Servietten", "Packung à 250 Stück", "Verbrauchsmaterial", "Großhandel A", DEFAULT_VISIBLE_TO, None, now),
            ("Reinigungsmittel", "Kanister à 5 Liter", "Reinigung", "Lieferant B", DEFAULT_VISIBLE_TO, None, now),
        ]
        con.executemany(
            """
            INSERT INTO products (name, package_size, category, source, visible_to, image_filename, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            demo,
        )
        con.commit()
    con.close()


def esc(s):
    return html.escape(str(s or ""))


def pdf_text(value, style):
    return Paragraph(esc(value), style)


def pdf_table_row(values, style):
    return [pdf_text(value, style) for value in values]


def pdf_viewer_href(pdf_filename):
    return "/pdf-viewer?file=" + quote_plus(os.path.basename(pdf_filename or ""))


def pdf_direct_href(pdf_filename):
    return "/orders/" + quote_plus(os.path.basename(pdf_filename or ""))


def pdf_download_href(pdf_filename):
    return "/orders-download/" + quote_plus(os.path.basename(pdf_filename or ""))


def slug_filename(filename):
    filename = os.path.basename(filename or "bild")
    name, ext = os.path.splitext(filename)
    ext = ext.lower() if ext.lower() in [".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif"] else ".jpg"
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-") or "produktbild"
    return f"{safe}-{uuid.uuid4().hex[:10]}{ext}"


def buyer_label(key):
    return location_label(key)


def visible_keys_from_text(text):
    return [x.strip() for x in (text or "").split(",") if x.strip()]


def product_visible_location_keys(text):
    keys = visible_keys_from_text(text)
    ids = location_ids()
    if NO_LOCATIONS_KEY in keys:
        return []
    if not keys or ALL_LOCATIONS_KEY in keys:
        return ids
    matching = [key for key in keys if key in ids]
    return matching or ids


def visible_labels(text):
    return location_labels_from_keys(visible_keys_from_text(text))


def role_label(role):
    labels = dict(ACCESS_ROLES)
    return labels.get(role or "standard", labels["standard"])


def role_options(selected="standard"):
    return "".join(
        f'<option value="{esc(key)}" {"selected" if key == selected else ""}>{esc(label)}</option>'
        for key, label in ACCESS_ROLES
    )


def location_can_order(location):
    return (location or {}).get("role", "standard") in ["standard", "b2b", "order_only", "manager"]


def prod_abwesenheiten_anschliessen():
    """AP11: Mitarbeiterabwesenheiten erscheinen als zusätzliche Terminart im bestehenden Unternehmenskalender (keine zweite Kalenderverwaltung)."""
    if per.kalender_quelle not in prod.ABWESENHEITS_QUELLEN:
        prod.ABWESENHEITS_QUELLEN.append(per.kalender_quelle)


def location_can_time(location):
    return bool((location or {}).get("time_tracking_enabled")) and (location or {}).get("role", "standard") in ["standard", "time_only", "manager"]


def store_visible_locations(keys):
    ids = location_ids()
    unique = [key for key in ids if key in set(keys)]
    if not unique:
        return NO_LOCATIONS_KEY
    return ALL_LOCATIONS_KEY if set(unique) == set(ids) else ",".join(unique)


def apply_category_visibility_for_location(location_id, categories):
    allowed = {normalize_text_key(category) for category in categories if category}
    all_locations = location_ids()
    con = db()
    rows = con.execute("SELECT id, category, visible_to FROM products WHERE deleted_at IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
    for row in rows:
        visible = product_visible_location_keys(row["visible_to"])
        category_keys = {normalize_text_key(category) for category in product_categories(row)}
        if category_keys & allowed:
            if location_id not in visible:
                visible.append(location_id)
        else:
            visible = [key for key in visible if key != location_id]
        visible = [key for key in all_locations if key in visible]
        con.execute("UPDATE products SET visible_to=? WHERE id=? AND unternehmen_id=?", (store_visible_locations(visible), row["id"], unternehmen_jetzt()))
    con.commit()
    con.close()


def time_greeting():
    today = berlin_now().date()
    if (today.month, today.day) in [(1, 1), (12, 25), (12, 26)]:
        return "Einen schönen Feiertag"
    hour = berlin_now().hour
    if hour < 11:
        return "Guten Morgen"
    if hour < 18:
        return "Guten Tag"
    return "Guten Abend"


def farewell_message():
    today = berlin_now().date()
    if today.weekday() >= 5:
        return "Hab ein schönes Wochenende und vielen Dank für deine Unterstützung."
    hour = berlin_now().hour
    if hour >= 18:
        return "Genieß deinen Abend und danke für deine Arbeit."
    if hour < 12:
        return "Danke, dass du heute schon mit angepackt hast."
    return "Danke für deinen Einsatz heute."


def normalize_text_key(text):
    text = (text or "").strip().lower()
    replacements = {
        "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss",
        "é": "e", "è": "e", "á": "a", "à": "a",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return re.sub(r"[^a-z0-9]+", "", text)


# =================================================================
#   Suche: ein Verfahren fuer alle Listen
#   Dieselben Regeln stecken in static/suche.js (dort fuer Listen,
#   die ohne Neuladen filtern). Aenderungen bitte an beiden Stellen.
# =================================================================

# Suchregeln: zentral in suchhilfe.py (Browserseite: static/suche.js)
suche_falten = such.falten
suche_ziel = such.ziel
suche_abstand = such.abstand
suche_token_passt = such.token_passt
suche_passt = such.passt
suche_filter = such.filtern


def suchfeld(kennung, platzhalter, zeilen_wahl, gruppen_wahl="", einheit="Einträge", klasse="vw-suche vw-suche-block",
             ueberschriften="", titel_wahl="", unter_wahl=""):
    """Suchfeld fuer eine Liste, die im Browser gefiltert wird (static/suche.js).
    zeilen_wahl: CSS-Auswahl der Zeilen, die ein data-suche tragen.
    gruppen_wahl: optionale Bloecke, die mit ausgeblendet werden, wenn nichts mehr passt."""
    gruppen_js = (f"document.querySelectorAll({json.dumps(gruppen_wahl)})" if gruppen_wahl else "null")
    return f"""
    <label class="{klasse}"><span class="sr-only">Suchen</span>
        <input type="search" id="{kennung}" placeholder="{esc(platzhalter)}" autocomplete="off"></label>
    <p class="vw-klein vw-suche-treffer" id="{kennung}Treffer" aria-live="polite"></p>
    <script>
    document.addEventListener('DOMContentLoaded', function () {{
      var feld = document.getElementById({json.dumps(kennung)});
      var treffer = document.getElementById({json.dumps(kennung + "Treffer")});
      if (!feld || !window.opSuche) return;
      window.opSuche.verbinden({{
        feld: feld,
        zeilen: function () {{ return document.querySelectorAll({json.dumps(zeilen_wahl)}); }},
        gruppen: function () {{ return {gruppen_js} || []; }},
        zeilenWahl: {json.dumps(zeilen_wahl + ":not([hidden])")},
        ueberschriften: {json.dumps(ueberschriften) if ueberschriften else "null"},
        titelWahl: {json.dumps(titel_wahl) if titel_wahl else "null"},
        unterWahl: {json.dumps(unter_wahl) if unter_wahl else "null"},
        zaehler: function (sichtbar, gesamt, gefiltert) {{
          if (treffer) treffer.textContent = gefiltert ? (sichtbar + ' von ' + gesamt + ' {esc(einheit)}') : '';
        }}
      }});
    }});
    </script>"""


def admin_orders_return_url(message="", error="", pdf="", open_location="", open_day=""):
    params = []
    if message:
        params.append(("msg", message))
    if error:
        params.append(("error", error))
    if pdf:
        params.append(("pdf", pdf))
    if open_location in ("offen", "erledigt", "rechnung", "einkauf"):
        if open_location == "einkauf":
            url = "/admin/einkauf"
            if params:
                url += "?" + urlencode(params)
            return url
        params.append(("ansicht", open_location))
        open_location = ""
    if open_location:
        params.append(("open_location", open_location))
    if open_day:
        params.append(("open_day", open_day))
    url = "/admin/orders"
    if params:
        url += "?" + urlencode(params)
    if open_location and open_day:
        url += "#orders-" + normalize_text_key(open_location) + "-" + normalize_text_key(open_day)
    return url


def location_full_assortment(location_id):
    """Standorte mit Vollsortiment sehen immer alle Produkte – auch neu angelegte."""
    location = next((l for l in get_locations() if l["id"] == location_id), None)
    return bool(location and location.get("full_assortment"))


def parse_visible_to(value):
    raw = (value or "").strip()
    if not raw or normalize_text_key(raw) in ["alle", "all", "jeder"]:
        return location_ids()
    parts = [p.strip() for p in re.split(r"[,;|/\n]+", raw) if p.strip()]
    keys = []
    for part in parts:
        norm = normalize_text_key(part)
        for location in get_locations():
            if norm == normalize_text_key(location["id"]) or norm == normalize_text_key(location["name"]):
                keys.append(location["id"])
                break
        else:
            for account in BUYER_ACCOUNTS:
                if norm == normalize_text_key(account["key"]) or norm == normalize_text_key(account["label"]):
                    keys.extend(location_ids())
                    break
    unique = []
    for key in keys:
        if key in location_ids() and key not in unique:
            unique.append(key)
    return unique or location_ids()


# Auch der Standortzugang läuft seit AP02 über echte Sitzungen. Der alte
# Token war aus dem Standortnamen und einer Unterschrift gebaut und galt
# unbegrenzt.


# Die alten Token-Funktionen sind mit AP02 entfallen. Das Admin-Cookie war
# ein fester Wert: immer gleich, ohne Ablauf, nach dem Abmelden weiter gültig
# (Befund S3). Jetzt liegt jede Sitzung in der Datenbank und lässt sich
# einzeln widerrufen – siehe sicherheit.sitzung_anlegen.


def get_products(active_only=True, buyer_key=None, sort="name_az", category_filter=""):
    con = db()
    q = "SELECT * FROM products"
    params = [unternehmen_jetzt()]
    conditions = ["deleted_at IS NULL", "unternehmen_id=?"]
    if active_only:
        conditions.append("active=1")
    if conditions:
        q += " WHERE " + " AND ".join(conditions)
    rows = list(con.execute(q, params).fetchall())
    con.close()

    if buyer_key and not location_full_assortment(buyer_key):
        rows = [p for p in rows if buyer_key in product_visible_location_keys(p["visible_to"])]

    if category_filter:
        rows = [p for p in rows if product_has_category(p, category_filter)]

    def name_key(p):
        return (p["name"] or "").lower()

    if sort == "name_za":
        rows.sort(key=name_key, reverse=True)
    elif sort == "category":
        rows.sort(key=lambda p: (product_categories(p)[0].lower(), name_key(p)))
    elif sort == "package":
        rows.sort(key=lambda p: ((p["package_size"] or "").lower(), name_key(p)))
    elif sort == "newest":
        rows.sort(key=lambda p: p["created_at"] or "", reverse=True)
    else:
        rows.sort(key=name_key)
    return rows


def get_source_names():
    con = db()
    rows = con.execute(
        "SELECT DISTINCT source FROM products WHERE deleted_at IS NULL AND unternehmen_id=? AND TRIM(source) != '' ORDER BY LOWER(source)",
        (unternehmen_jetzt(),)
    ).fetchall()
    con.close()
    return [row["source"] for row in rows if row["source"]]


def get_min_stock_items_for_location(location, buyer_key=None):
    if not location or not location.get("min_stock_enabled"):
        return []
    products_by_id = {
        str(product["id"]): product
        for product in get_products(False, sort="category")
    }
    items = []
    for item in normalize_min_stock_items(location.get("min_stock_items", [])):
        product = products_by_id.get(str(item.get("product_id")))
        if not product:
            continue
        items.append({"product": product, "quantity": int(item.get("quantity") or 0)})
    return items


def get_all_categories(active_only=True, include_deleted=False):
    con = db()
    q = "SELECT * FROM categories"
    conditions = ["unternehmen_id={}".format(int(unternehmen_jetzt()))]
    if active_only:
        conditions.append("active=1")
    if not include_deleted:
        conditions.append("deleted_at IS NULL")
    if conditions:
        q += " WHERE " + " AND ".join(conditions)
    q += " ORDER BY LOWER(name)"
    rows = con.execute(q).fetchall()
    con.close()
    return rows


def get_category_names(active_only=True):
    names = [row["name"] for row in get_all_categories(active_only=active_only)]
    if "Allgemein" not in names:
        names.insert(0, "Allgemein")
    return names


def split_categories(value):
    raw = str(value or "").strip()
    if not raw:
        return ["Allgemein"]
    parts = [part.strip() for part in re.split(r"[,;|/\n]+", raw) if part.strip()]
    unique = []
    seen = set()
    for part in parts or ["Allgemein"]:
        key = normalize_text_key(part)
        if key and key not in seen:
            unique.append(part)
            seen.add(key)
    return unique or ["Allgemein"]


def category_text(categories):
    return ", ".join(categories or ["Allgemein"])


def product_categories(product_or_value):
    if isinstance(product_or_value, sqlite3.Row) or isinstance(product_or_value, dict):
        return split_categories(product_or_value["category"] if product_or_value["category"] else "Allgemein")
    return split_categories(product_or_value)


def product_has_category(product_or_value, category):
    wanted = normalize_text_key(category or "Allgemein")
    return any(normalize_text_key(item) == wanted for item in product_categories(product_or_value))


def category_input_name(prefix, category):
    return f"{prefix}_{normalize_text_key(category)}"


def category_checkboxes(name_prefix, selected_categories=None):
    selected_keys = {normalize_text_key(category) for category in (selected_categories or [])}
    return "".join(
        f'<label class="visibility-option"><input type="checkbox" name="{esc(category_input_name(name_prefix, category))}" value="1" {"checked" if normalize_text_key(category) in selected_keys else ""}><span>{esc(category)}</span></label>'
        for category in visible_category_names(selected_keys)
    )


def visible_category_names(selected_keys=None):
    """Alle Gruppen – die leere Standardgruppe 'Allgemein' nur, wenn sie benutzt wird."""
    selected_keys = selected_keys or set()
    names = get_category_names(True)
    if "Allgemein" in names and "allgemein" not in selected_keys:
        con = db()
        rows = con.execute("SELECT category FROM products WHERE deleted_at IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
        con.close()
        if not any(product_has_category(row["category"], "Allgemein") for row in rows):
            names = [name for name in names if name != "Allgemein"]
    return names


def form_categories(form, prefix, fallback=None):
    names = get_category_names(True)
    selected = [category for category in names if str(form.get(category_input_name(prefix, category), "")).strip()]
    return selected or (fallback or ["Allgemein"])


def ensure_category(name):
    con = db()
    name = ensure_category_in_connection(con, name, active=1)
    sync_category_metadata(con)
    con.commit()
    con.close()
    return name


def ensure_categories(categories):
    cleaned = []
    for category in categories or ["Allgemein"]:
        ensured = ensure_category(category)
        if normalize_text_key(ensured) not in {normalize_text_key(item) for item in cleaned}:
            cleaned.append(ensured)
    return cleaned or ["Allgemein"]


def get_product(product_id):
    con = db()
    row = con.execute("SELECT * FROM products WHERE id=? AND deleted_at IS NULL AND unternehmen_id=?", (product_id, unternehmen_jetzt())).fetchone()
    con.close()
    return row


def get_categories_for_buyer(buyer_key=None):
    products = get_products(True, buyer_key=buyer_key, sort="category")
    categories = sorted({category for p in products for category in product_categories(p)}, key=lambda x: x.lower())
    return categories



def filter_products_by_search(products, search_text, include_source=False):
    if not (search_text or "").strip():
        return products

    def text_von(p):
        values = [p["name"], category_text(product_categories(p)), p["package_size"]]
        if "artikelnummer" in p.keys():
            values.append(p["artikelnummer"])
        if include_source:
            values.extend([p["source"], visible_labels(p["visible_to"])])
        return " ".join(str(v or "") for v in values)

    return suche_filter(products, search_text, text_von)


def normalize_whatsapp_number(number):
    # WhatsApp wa.me erwartet internationale Nummern ohne +, Leerzeichen oder Sonderzeichen.
    return re.sub(r"\D+", "", number or "")


def whatsapp_order_link(order):
    settings = load_settings()
    number = normalize_whatsapp_number(settings.get("whatsapp_number", ""))
    if not number:
        return ""
    if order.get("pdf_filename") and order.get("base_url"):
        pdf_hint = f"PDF: {str(order.get('base_url')).rstrip('/')}/orders/{order.get('pdf_filename')}"
    elif order.get("pdf_filename"):
        pdf_hint = f"PDF im Adminbereich: /orders/{order.get('pdf_filename', '')}"
    else:
        pdf_hint = "PDF ist im Adminbereich abrufbar."
    text = (
        f"Neue interne Bestellung {order.get('order_number', '')}\n"
        f"Standortzugang: {order.get('buyer_group', '')}\n"
        f"Standort: {order.get('location', '')}\n"
        f"Besteller: {order.get('ordered_by', '')}\n"
        f"Datum: {order.get('created_at', '')}\n"
        f"{pdf_hint}"
    )
    return f"https://wa.me/{number}?text={quote_plus(text)}"


HEADER_ALIASES = {
    "name": ["produktname", "produkt", "name", "artikel", "artikelname"],
    "package_size": ["gebindegroesse", "gebindegrosse", "gebinde", "verpackung", "package_size", "packaging", "einheit"],
    "category": ["kategorie", "category", "gruppe", "warengruppe"],
    "source": ["bezugsquelle", "source", "lieferant", "lieferantname", "supplier"],
    "visible_to": ["sichtbarfuer", "sichtbarkeit", "visibleto", "visible_to", "bestellerbereich", "zielgruppe"],
}


def canonical_header(header):
    norm = normalize_text_key(header)
    for key, aliases in HEADER_ALIASES.items():
        if norm in aliases:
            return key
    return norm


def parse_csv_products(uploaded_file):
    raw = uploaded_file.content or b""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="replace")
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t,")
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ";"
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    return normalize_import_rows(reader)


def parse_xlsx_products(uploaded_file):
    try:
        from openpyxl import load_workbook
    except Exception as exc:
        raise RuntimeError("Für Excel-Import bitte zuerst installieren: python -m pip install openpyxl") from exc
    wb = load_workbook(io.BytesIO(uploaded_file.content), read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(x or "").strip() for x in rows[0]]
    data = []
    for row in rows[1:]:
        if not row or not any(str(x or "").strip() for x in row):
            continue
        data.append({headers[i]: row[i] if i < len(row) else "" for i in range(len(headers))})
    return normalize_import_rows(data)


def normalize_import_rows(rows):
    normalized = []
    for raw_row in rows:
        item = {}
        for header, value in dict(raw_row).items():
            key = canonical_header(header)
            if key in ["name", "package_size", "category", "source", "visible_to"]:
                item[key] = str(value or "").strip()
        if any(item.get(k) for k in ["name", "package_size", "source"]):
            normalized.append(item)
    return normalized


def parse_import_file(uploaded_file):
    filename = (uploaded_file.filename or "").lower()
    if filename.endswith(".xlsx"):
        return parse_xlsx_products(uploaded_file)
    if filename.endswith(".csv"):
        return parse_csv_products(uploaded_file)
    raise RuntimeError("Bitte eine CSV- oder Excel-Datei auswählen.")


def parse_order_created_at(value):
    text = str(value or "").strip()
    if not text:
        return datetime.min
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return datetime.min


def order_created_sort_key(order):
    try:
        order_id = int(order["id"])
    except (TypeError, ValueError, KeyError):
        order_id = 0
    return (parse_order_created_at(order["created_at"] if "created_at" in order.keys() else ""), order_id)


def get_orders():
    con = db()
    # AP05: nur das eigene Unternehmen und ohne das PDF-Bündel (pdf_data) – die Liste
    # braucht es nicht, und es machte die Seite bei vielen Bestellungen langsam.
    rows = con.execute(
        "SELECT id, order_number, location, ordered_by, buyer_group, note, pdf_filename, order_image_filename, "
        "completed_at, created_at, tag, bestellt_am FROM orders WHERE unternehmen_id=?", (unternehmen_jetzt(),)
    ).fetchall()
    con.close()
    rows = sorted(rows, key=order_created_sort_key, reverse=True)
    return rows


def order_day_key(order):
    dt = parse_order_created_at(order["created_at"] if "created_at" in order.keys() else "")
    if dt == datetime.min:
        return "ohne-datum"
    return dt.strftime("%Y-%m-%d")


def order_day_label(day_key):
    try:
        return datetime.strptime(day_key, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return "Ohne Datum"


def format_iso_date(value):
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return value or ""


def order_day_sort_key(day_key):
    try:
        return datetime.strptime(day_key, "%Y-%m-%d")
    except ValueError:
        return datetime.min


def get_open_order_product_ids(location_name):
    return set(get_open_order_product_quantities(location_name).keys())


def get_open_order_product_quantities(location_name):
    con = db()
    rows = con.execute(
        """
        SELECT oi.product_id, SUM(oi.quantity) AS total_quantity
        FROM order_items oi
        JOIN orders o ON o.id = oi.order_id
        WHERE o.completed_at IS NULL
          AND oi.product_id IS NOT NULL
          AND oi.quantity > 0
          AND oi.completed_at IS NULL
          AND oi.deleted_at IS NULL
          AND o.location = ?
          AND o.unternehmen_id = ?
        GROUP BY oi.product_id
        """,
        (location_name or "", unternehmen_jetzt()),
    ).fetchall()
    con.close()
    return {
        str(row["product_id"]): int(row["total_quantity"] or 0)
        for row in rows
        if row["product_id"] is not None and int(row["total_quantity"] or 0) > 0
    }


def set_orders_completed(order_ids, completed=True):
    order_ids = [str(order_id) for order_id in order_ids if str(order_id).isdigit()]
    if not order_ids:
        return 0
    placeholders = ",".join("?" for _ in order_ids)
    completed_at = berlin_now().strftime("%d.%m.%Y %H:%M") if completed else None
    con = db()
    con.execute(f"UPDATE orders SET completed_at=? WHERE unternehmen_id=? AND id IN ({placeholders})", [completed_at, unternehmen_jetzt()] + order_ids)
    con.commit()
    changed = con.total_changes
    con.close()
    return changed


def set_order_items_completed(item_ids, completed=True):
    item_ids = [str(item_id) for item_id in item_ids if str(item_id).isdigit()]
    if not item_ids:
        return 0
    placeholders = ",".join("?" for _ in item_ids)
    completed_at = berlin_now().strftime("%d.%m.%Y %H:%M") if completed else None
    con = db()
    con.execute(
        f"UPDATE order_items SET completed_at=? WHERE id IN ({placeholders}) AND deleted_at IS NULL "
        "AND order_id IN (SELECT id FROM orders WHERE unternehmen_id=?)",
        [completed_at] + item_ids + [unternehmen_jetzt()],
    )
    con.commit()
    changed = con.total_changes
    con.close()
    return changed


def delete_order_items_by_ids(item_ids):
    item_ids = [str(item_id) for item_id in item_ids if str(item_id).isdigit()]
    if not item_ids:
        return 0
    placeholders = ",".join("?" for _ in item_ids)
    con = db()
    con.execute(
        f"UPDATE order_items SET deleted_at=? WHERE id IN ({placeholders}) AND deleted_at IS NULL "
        "AND order_id IN (SELECT id FROM orders WHERE unternehmen_id=?)",
        [berlin_now().isoformat(timespec="seconds")] + item_ids + [unternehmen_jetzt()],
    )
    con.commit()
    changed = con.total_changes
    con.close()
    return changed


def get_order_items(order_id):
    con = db()
    rows = con.execute(
        "SELECT i.* FROM order_items i JOIN orders o ON o.id = i.order_id "
        "WHERE i.order_id=? AND o.unternehmen_id=? AND i.deleted_at IS NULL ORDER BY i.category, i.product_name",
        (order_id, unternehmen_jetzt()),
    ).fetchall()
    con.close()
    return rows


def empty_cart_state():
    return {"items": {}, "details": {"ordered_by": "", "note": ""}}


def sanitize_cart_state(raw_state):
    if not isinstance(raw_state, dict):
        return empty_cart_state()
    raw_items = raw_state.get("items")
    if not isinstance(raw_items, dict):
        raw_items = raw_state
    items = {}
    for product_id, qty in raw_items.items():
        product_id = str(product_id or "").strip()
        if not product_id.isdigit():
            continue
        try:
            number = int(qty)
        except (TypeError, ValueError):
            number = 0
        number = max(0, min(number, MAX_ORDER_QUANTITY))
        if number > 0:
            items[product_id] = number
    raw_details = raw_state.get("details") if isinstance(raw_state.get("details"), dict) else {}
    details = {
        "ordered_by": str(raw_details.get("ordered_by", ""))[:120].strip(),
        "note": str(raw_details.get("note", ""))[:2000].strip(),
    }
    return {"items": items, "details": details}


def cart_state_has_content(state):
    details = state.get("details") or {}
    return bool(state.get("items") or details.get("ordered_by") or details.get("note"))


def get_cart_draft(location_id):
    if not location_id:
        return empty_cart_state(), "", 0
    con = db()
    row = con.execute("SELECT cart_json, updated_at, revision FROM cart_drafts_v2 WHERE location_id=? AND unternehmen_id=?",
                      (location_id, unternehmen_jetzt())).fetchone()
    con.close()
    if not row:
        return empty_cart_state(), "", 0
    try:
        state = sanitize_cart_state(json.loads(row["cart_json"] or "{}"))
    except Exception:
        state = empty_cart_state()
    return state, row["updated_at"] or "", row["revision"] or 0


def save_cart_draft(location_id, state):
    """Ersetzt den ganzen Zwischenspeicher (nur für ältere Seitenstände im Browser-Cache)."""
    if not location_id:
        return
    state = sanitize_cart_state(state)
    uid = unternehmen_jetzt()
    con = db()
    try:
        with dbk.transaktion(con):
            if cart_state_has_content(state):
                con.execute(
                    """
                    INSERT INTO cart_drafts_v2 (unternehmen_id, location_id, cart_json, updated_at, revision)
                    VALUES (?, ?, ?, ?, 1)
                    ON CONFLICT(unternehmen_id, location_id) DO UPDATE SET cart_json=excluded.cart_json,
                        updated_at=excluded.updated_at, revision=cart_drafts_v2.revision+1
                    """,
                    (uid, location_id, json.dumps(state, ensure_ascii=False), berlin_now().isoformat(timespec="seconds")),
                )
            else:
                con.execute("DELETE FROM cart_drafts_v2 WHERE location_id=? AND unternehmen_id=?", (location_id, uid))
    finally:
        con.close()


def merge_cart_draft(location_id, delta, details):
    """Wendet NUR die Änderungen eines Geräts an (Artikel -> neue Menge, 0 = entfernt).

    Zwei Geräte desselben Standorts, die verschiedene Artikel ändern, überschreiben sich so nicht gegenseitig;
    bei demselben Artikel gilt die letzte Änderung. Lesen, Verrechnen und Schreiben passieren in EINER
    Datenbanktransaktion. ``details`` (Name, Notiz) ersetzt die bisherigen nur, wenn angegeben. -> neuer Gesamtstand
    """
    uid = unternehmen_jetzt()
    aenderungen = {}
    for pid, menge in (delta.items() if isinstance(delta, dict) else []):
        pid = str(pid or "").strip()
        if not pid.isdigit():
            continue
        try:
            aenderungen[pid] = max(0, min(int(menge), MAX_ORDER_QUANTITY))
        except (TypeError, ValueError):
            continue
    con = db()
    try:
        with dbk.transaktion(con):
            row = con.execute("SELECT cart_json FROM cart_drafts_v2 WHERE location_id=? AND unternehmen_id=?",
                              (location_id, uid)).fetchone()
            try:
                aktuell = sanitize_cart_state(json.loads(row["cart_json"] or "{}")) if row else empty_cart_state()
            except Exception:
                aktuell = empty_cart_state()
            items = dict(aktuell["items"])
            for pid, menge in aenderungen.items():
                if menge > 0:
                    items[pid] = menge
                else:
                    items.pop(pid, None)
            neu = sanitize_cart_state({"items": items, "details": details if isinstance(details, dict) else aktuell["details"]})
            if cart_state_has_content(neu):
                con.execute(
                    """
                    INSERT INTO cart_drafts_v2 (unternehmen_id, location_id, cart_json, updated_at, revision)
                    VALUES (?, ?, ?, ?, 1)
                    ON CONFLICT(unternehmen_id, location_id) DO UPDATE SET cart_json=excluded.cart_json,
                        updated_at=excluded.updated_at, revision=cart_drafts_v2.revision+1
                    """,
                    (uid, location_id, json.dumps(neu, ensure_ascii=False), berlin_now().isoformat(timespec="seconds")),
                )
            else:
                con.execute("DELETE FROM cart_drafts_v2 WHERE location_id=? AND unternehmen_id=?", (location_id, uid))
            return neu
    finally:
        con.close()


def delete_cart_draft(location_id):
    if not location_id:
        return
    con = db()
    try:
        with dbk.transaktion(con):
            con.execute("DELETE FROM cart_drafts_v2 WHERE location_id=? AND unternehmen_id=?", (location_id, unternehmen_jetzt()))
    finally:
        con.close()


# Das Unternehmen der gerade bearbeiteten Anfrage. Es wird zu Beginn jeder
# Anfrage aus der Sitzung gesetzt (nie aus Adresse oder Formular) und von den
# Abfragen auf Standort-Nachrichten und Tagesaufgaben verwendet (AP03).
_ANFRAGE = threading.local()


def rechte_mit_standort(person, unternehmen_id):
    """Rechte eines Kontos **einschließlich** der Standortmarkierungen (für Hintergrundläufe, z. B. Push)."""
    rechte = set(sich.rechte_von(person, unternehmen_id))
    eintrag = sich.rolle_von(person, unternehmen_id)
    rechte |= zugs.markierungen(person["id"], unternehmen_id, eintrag["rolle"] if eintrag else "")
    return rechte


@contextmanager
def unternehmen_setzen_kontext(uid):
    """Für Hintergrundarbeiten (AP12): rechnet vorübergehend mit dem Unternehmen ``uid``, als käme die Anfrage aus dessen Sitzung."""
    alt = getattr(_ANFRAGE, "unternehmen_id", None)
    _ANFRAGE.unternehmen_id = int(uid)
    try:
        yield
    finally:
        if alt is None:
            try:
                del _ANFRAGE.unternehmen_id
            except AttributeError:
                pass
        else:
            _ANFRAGE.unternehmen_id = alt


def unternehmen_jetzt():
    return int(getattr(_ANFRAGE, "unternehmen_id", mand.STAMM_UNTERNEHMEN) or mand.STAMM_UNTERNEHMEN)


def get_cockpit_states(location_id):
    if not location_id:
        return {}
    con = db()
    rows = con.execute(
        "SELECT item_type, item_id, state FROM cockpit_item_states WHERE location_id=? AND unternehmen_id=?",
        (location_id, unternehmen_jetzt()),
    ).fetchall()
    con.close()
    return {(row["item_type"], row["item_id"]): row["state"] for row in rows}


def get_cockpit_state_details(location_id):
    if not location_id:
        return {}
    con = db()
    rows = con.execute(
        "SELECT item_type, item_id, state, completed_by, updated_at FROM cockpit_item_states WHERE location_id=? AND unternehmen_id=?",
        (location_id, unternehmen_jetzt()),
    ).fetchall()
    con.close()
    return {
        (row["item_type"], row["item_id"]): {
            "state": row["state"],
            "completed_by": row["completed_by"] or "",
            "updated_at": row["updated_at"] or "",
        }
        for row in rows
    }


def cockpit_state_is_from_today(state_info):
    updated_at = (state_info or {}).get("updated_at", "")
    try:
        return datetime.strptime(updated_at, "%d.%m.%Y %H:%M").date() == berlin_now().date()
    except ValueError:
        return False


def set_cockpit_state(location_id, item_type, item_id, state, completed_by="", person_id=""):
    if not location_id or item_type not in ["task", "order", "production_job"] or not item_id:
        return False
    state = str(state or "").strip()
    valid_states = {
        "task": ["open", "done"],
        "order": ["open", "paid_picked", "picked_invoice"],
        "production_job": ["open", "started", "done"],
    }
    if state not in valid_states[item_type]:
        state = "open"
    con = db()
    if state == "open":
        con.execute(
            "DELETE FROM cockpit_item_states WHERE location_id=? AND item_type=? AND item_id=? AND unternehmen_id=?",
            (location_id, item_type, item_id, unternehmen_jetzt()),
        )
    else:
        con.execute(
            """
            INSERT INTO cockpit_item_states (location_id, item_type, item_id, state, completed_by, updated_at, unternehmen_id, mitarbeiter_id, erledigt_iso)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(location_id, item_type, item_id) DO UPDATE SET state=excluded.state, completed_by=excluded.completed_by, updated_at=excluded.updated_at,
                mitarbeiter_id=excluded.mitarbeiter_id, erledigt_iso=excluded.erledigt_iso
            WHERE cockpit_item_states.unternehmen_id=excluded.unternehmen_id
            """,
            (location_id, item_type, item_id, state, completed_by, berlin_now().strftime("%d.%m.%Y %H:%M"), unternehmen_jetzt(),
             person_id or None, berlin_now().strftime("%Y-%m-%d %H:%M:%S")),
        )
    con.commit()
    con.close()
    return True


def create_cockpit_message(location_id, recipient_name, sender_role, sender_name, message):
    location = find_location(location_id)
    recipient_name = (recipient_name or "").strip()
    sender_role = "admin" if sender_role == "admin" else "location"
    sender_name = (sender_name or "").strip() or ("Admin" if sender_role == "admin" else (location or {}).get("name", "Standort"))
    message = (message or "").strip()
    if not location or not recipient_name or not message:
        return False
    now = berlin_now().strftime("%d.%m.%Y %H:%M")
    con = db()
    con.execute(
        """
        INSERT INTO cockpit_messages (
            location_id, location_name, recipient_name, sender_role, sender_name,
            message, read_by_admin_at, read_by_location_at, created_at, unternehmen_id
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            location["id"],
            location["name"],
            recipient_name[:120],
            sender_role,
            sender_name[:120],
            message[:2000],
            now if sender_role == "admin" else None,
            now if sender_role == "location" else None,
            now,
            unternehmen_jetzt(),
        ),
    )
    con.commit()
    con.close()
    return True


def count_unread_messages(for_role, location_id=""):
    con = db()
    if for_role == "admin":
        row = con.execute("SELECT COUNT(*) AS count FROM cockpit_messages WHERE sender_role='location' AND read_by_admin_at IS NULL AND unternehmen_id=?",
            (unternehmen_jetzt(),),
        ).fetchone()
    else:
        row = con.execute(
            "SELECT COUNT(*) AS count FROM cockpit_messages WHERE location_id=? AND sender_role='admin' AND read_by_location_at IS NULL AND unternehmen_id=?",
            (location_id, unternehmen_jetzt()),
        ).fetchone()
    con.close()
    return int(row["count"] or 0) if row else 0


def unread_message_recipients(location_id):
    return [
        thread for thread in cockpit_message_threads(location_id)
        if int(thread.get("unread_location") or 0) > 0
    ]


def cockpit_message_threads(location_id=""):
    con = db()
    if location_id:
        rows = con.execute(
            "SELECT * FROM cockpit_messages WHERE location_id=? AND unternehmen_id=? ORDER BY id DESC",
            (location_id, unternehmen_jetzt()),
        ).fetchall()
    else:
        rows = con.execute("SELECT * FROM cockpit_messages WHERE unternehmen_id=? ORDER BY id DESC",
                           (unternehmen_jetzt(),)).fetchall()
    con.close()
    threads = {}
    for row in rows:
        key = message_thread_key(row["location_id"], row["recipient_name"])
        entry = threads.setdefault(
            key,
            {
                "location_id": row["location_id"],
                "location_name": row["location_name"],
                "recipient_name": row["recipient_name"],
                "last_created_at": row["created_at"],
                "last_message": row["message"],
                "count": 0,
                "unread_admin": 0,
                "unread_location": 0,
            },
        )
        entry["count"] += 1
        if row["sender_role"] == "location" and not row["read_by_admin_at"]:
            entry["unread_admin"] += 1
        if row["sender_role"] == "admin" and not row["read_by_location_at"]:
            entry["unread_location"] += 1
    return sorted(threads.values(), key=lambda item: item["last_created_at"], reverse=True)


def get_cockpit_messages(location_id, recipient_name, mark_read_for=""):
    location_id = (location_id or "").strip()
    recipient_name = (recipient_name or "").strip()
    if not location_id or not recipient_name:
        return []
    con = db()
    if mark_read_for in ["admin", "location"]:
        column = "read_by_admin_at" if mark_read_for == "admin" else "read_by_location_at"
        sender = "location" if mark_read_for == "admin" else "admin"
        con.execute(
            f"UPDATE cockpit_messages SET {column}=? WHERE location_id=? AND recipient_name=? COLLATE NOCASE AND sender_role=? AND {column} IS NULL AND unternehmen_id=?",
            (berlin_now().strftime("%d.%m.%Y %H:%M"), location_id, recipient_name, sender, unternehmen_jetzt()),
        )
        con.commit()
    rows = con.execute(
        "SELECT * FROM cockpit_messages WHERE location_id=? AND recipient_name=? COLLATE NOCASE AND unternehmen_id=? ORDER BY id",
        (location_id, recipient_name, unternehmen_jetzt()),
    ).fetchall()
    con.close()
    return rows


def cockpit_invoice_orders():
    invoice_rows = []
    for location in get_locations():
        if is_production_location(location):
            continue
        states = get_cockpit_state_details(location["id"])
        for item in normalize_cockpit_orders(location.get("cockpit_orders", [])):
            info = states.get(("order", item["id"]), {})
            if item.get("active") and info.get("state") == "picked_invoice":
                invoice_rows.append({
                    "location": location,
                    "item": item,
                    "updated_at": info.get("updated_at", ""),
                })
    return sorted(invoice_rows, key=lambda row: (row["location"]["name"].lower(), row["updated_at"], row["item"]["title"].lower()))


def get_order_by_pdf_filename(pdf_filename):
    con = db()
    row = con.execute("SELECT * FROM orders WHERE pdf_filename=? AND unternehmen_id=?", (pdf_filename, unternehmen_jetzt())).fetchone()
    con.close()
    return row


def store_pdf_file(filename, data):
    con = db()
    con.execute(
        """
        INSERT INTO pdf_files (filename, pdf_data, created_at, unternehmen_id)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(filename) DO UPDATE SET pdf_data=excluded.pdf_data, created_at=excluded.created_at
        """,
        (filename, data, berlin_now().strftime("%d.%m.%Y %H:%M"), unternehmen_jetzt()),
    )
    con.commit()
    con.close()


def get_cached_pdf_file(filename):
    con = db()
    row = con.execute("SELECT pdf_data FROM pdf_files WHERE filename=? AND unternehmen_id=?", (filename, unternehmen_jetzt())).fetchone()
    con.close()
    return bytes(row["pdf_data"]) if row and row["pdf_data"] else None


def get_orders_by_ids(order_ids):
    order_ids = [str(order_id) for order_id in order_ids if str(order_id).isdigit()]
    if not order_ids:
        return []
    placeholders = ",".join("?" for _ in order_ids)
    con = db()
    rows = con.execute(
        f"SELECT * FROM orders WHERE unternehmen_id=? AND id IN ({placeholders}) ORDER BY created_at, id",
        [unternehmen_jetzt()] + order_ids,
    ).fetchall()
    con.close()
    return rows


def delete_orders_by_ids(order_ids):
    order_ids = [str(order_id) for order_id in order_ids if str(order_id).isdigit()]
    if not order_ids:
        return 0
    orders = get_orders_by_ids(order_ids)
    if not orders:
        return 0
    order_ids = [str(order["id"]) for order in orders]  # AP05: nur Bestellungen des eigenen Unternehmens
    placeholders = ",".join("?" for _ in order_ids)
    con = db()
    try:
        con.execute(f"DELETE FROM order_items WHERE order_id IN ({placeholders})", order_ids)
        con.execute(f"DELETE FROM orders WHERE id IN ({placeholders}) AND unternehmen_id=?", order_ids + [unternehmen_jetzt()])
        pdf_names = [order["pdf_filename"] for order in orders if order["pdf_filename"]]
        if pdf_names:
            pdf_placeholders = ",".join("?" for _ in pdf_names)
            con.execute(f"DELETE FROM pdf_files WHERE filename IN ({pdf_placeholders})", pdf_names)
        con.commit()
    finally:
        con.close()

    for order in orders:
        for directory, filename in (
            (ORDER_DIR, order["pdf_filename"]),
            (ORDER_IMAGE_DIR, order["order_image_filename"]),
        ):
            if not filename:
                continue
            path = os.path.join(directory, os.path.basename(filename))
            if os.path.exists(path):
                try:
                    os.remove(path)
                except OSError:
                    pass
    return len(orders)


def today_iso():
    return berlin_now().date().isoformat()


def current_month():
    return berlin_now().strftime("%Y-%m")


def floor_now_to_quarter():
    now = berlin_now()
    return now.hour * 60 + (now.minute // 15) * 15


def time_options(limit_minutes=None):
    if limit_minutes is None:
        limit_minutes = 23 * 60 + 45
    limit_minutes = max(0, min(limit_minutes, 23 * 60 + 45))
    return [hhmm_from_minutes(minutes) for minutes in range(0, limit_minutes + 1, 15)]


def time_options_between(start_minutes, end_minutes):
    start_minutes = max(0, min(start_minutes, 23 * 60 + 45))
    end_minutes = max(0, min(end_minutes, 23 * 60 + 45))
    start_minutes = (start_minutes // 15) * 15
    end_minutes = (end_minutes // 15) * 15
    if start_minutes > end_minutes:
        start_minutes = end_minutes
    return [hhmm_from_minutes(minutes) for minutes in range(start_minutes, end_minutes + 1, 15)]


def recent_end_time_options(limit_minutes, window_minutes=120):
    return time_options_between(limit_minutes - window_minutes, limit_minutes)


def option_html(options, selected=""):
    return "".join(f'<option value="{esc(value)}" {"selected" if value == selected else ""}>{esc(value)}</option>' for value in options)


def location_time_limit_minutes(location):
    limits = [floor_now_to_quarter()]
    max_end = (location or {}).get("time_tracking_max_end", "")
    if is_valid_hhmm(max_end):
        limits.append(minutes_from_hhmm(max_end))
    return min(value for value in limits if value is not None)


def is_time_tracking_enabled(location_id):
    location = find_location(location_id)
    return bool(location and location.get("time_tracking_enabled"))


def format_duration(minutes):
    minutes = int(minutes or 0)
    hours = minutes // 60
    rest = minutes % 60
    return f"{hours}:{rest:02d} Std."


def validate_time_entry(location, employee_name, work_location, start_time, end_time, admin=False):
    employee_name = (employee_name or "").strip()
    work_location = (work_location or "").strip()
    start_time = (start_time or "").strip()
    end_time = (end_time or "").strip()
    if not employee_name:
        return None, "Bitte den Namen des Mitarbeiters eintragen."
    if not work_location:
        return None, "Bitte Einsatzort oder Filiale eintragen."
    if not is_valid_clock_time(start_time):
        return None, "Bitte eine gültige Anfangszeit auswählen."
    if not is_valid_hhmm(end_time):
        return None, "Bitte die Endzeit in 15-Minuten-Schritten auswählen."
    start_minutes = minutes_from_clock_time(start_time)
    end_minutes = minutes_from_hhmm(end_time)
    if end_minutes <= start_minutes:
        return None, "Die Endzeit muss nach der Anfangszeit liegen."
    if not admin:
        if end_minutes > floor_now_to_quarter():
            return None, "Die Endzeit darf nicht in der Zukunft liegen."
        max_end = (location or {}).get("time_tracking_max_end", "")
        if is_valid_hhmm(max_end) and end_minutes > minutes_from_hhmm(max_end):
            return None, f"Die Endzeit darf für diesen Standort nicht nach {max_end} liegen."
        window_start = max(0, location_time_limit_minutes(location) - 120)
        if end_minutes < window_start:
            return None, "Die Endzeit muss im aktuellen 2-Stunden-Fenster liegen."
    return end_minutes - start_minutes, ""


def get_time_entries(month=None, employee="", work_location=""):
    month = (month or current_month()).strip()
    con = db()
    q = "SELECT * FROM time_entries WHERE work_date LIKE ? AND unternehmen_id=?"        # AP11: nur das eigene Unternehmen
    params = [f"{month}%", unternehmen_jetzt()]
    if employee:
        q += " AND employee_name LIKE ?"
        params.append(f"%{employee}%")
    if work_location:
        q += " AND work_location LIKE ?"
        params.append(f"%{work_location}%")
    q += " ORDER BY work_date DESC, employee_name COLLATE NOCASE, start_time"
    rows = con.execute(q, params).fetchall()
    con.close()
    return rows


def summarize_time_entries(entries):
    by_employee = {}
    by_location = {}
    matrix = {}
    for entry in entries:
        minutes = entry["duration_minutes"] or 0
        employee = entry["employee_name"] or "Ohne Namen"
        work_location = entry["work_location"] or "Ohne Einsatzort"
        by_employee[employee] = by_employee.get(employee, 0) + minutes
        by_location[work_location] = by_location.get(work_location, 0) + minutes
        matrix.setdefault(employee, {})
        matrix[employee][work_location] = matrix[employee].get(work_location, 0) + minutes
    return by_employee, by_location, matrix


def time_entry_by_id(entry_id):
    con = db()
    row = con.execute("SELECT * FROM time_entries WHERE id=? AND unternehmen_id=?", (entry_id, unternehmen_jetzt())).fetchone()
    con.close()
    return row


def find_duplicate_time_entry(employee_name, work_date, start_time, end_time, exclude_id=None):
    start_minutes = minutes_from_clock_time(start_time)
    end_minutes = minutes_from_hhmm(end_time)
    if start_minutes is None or end_minutes is None:
        return None
    q = """
        SELECT * FROM time_entries
        WHERE work_date=?
          AND employee_name = ? COLLATE NOCASE
          AND unternehmen_id=?
    """
    params = [work_date, employee_name, unternehmen_jetzt()]
    if exclude_id:
        q += " AND id<>?"
        params.append(exclude_id)
    con = db()
    rows = con.execute(q, params).fetchall()
    con.close()
    for row in rows:
        existing_start = minutes_from_clock_time(row["start_time"])
        existing_end = minutes_from_hhmm(row["end_time"])
        if existing_start is None or existing_end is None:
            continue
        if existing_start < end_minutes and start_minutes < existing_end:
            return row
    return None


def build_time_export(month):
    entries = get_time_entries(month)
    by_employee, by_location, matrix = summarize_time_entries(entries)
    employees_by_key = employee_settings_map()
    entries_by_employee = {}
    for entry in entries:
        entries_by_employee.setdefault(entry["employee_name"] or "Ohne Namen", []).append(entry)

    filename = f"zeiterfassung_{month}.pdf"
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, rightMargin=12 * mm, leftMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TimeExportTitle", parent=styles["Title"], fontSize=18, leading=22, spaceAfter=8)
    section_style = ParagraphStyle("TimeExportSection", parent=styles["Heading2"], fontSize=12.5, leading=15, spaceBefore=10, spaceAfter=6)
    small_style = ParagraphStyle("TimeExportSmall", parent=styles["BodyText"], fontSize=7.5, leading=9)
    normal_style = ParagraphStyle("TimeExportNormal", parent=styles["BodyText"], fontSize=9, leading=11)
    story = [
        Paragraph(f"Zeiterfassung {esc(month)}", title_style),
        Paragraph(f"Erstellt am {esc(berlin_now().strftime('%d.%m.%Y %H:%M'))}", normal_style),
        Spacer(1, 4 * mm),
    ]

    def p(value, style=small_style):
        return Paragraph(esc(str(value or "")), style)

    def styled_table(rows, widths):
        table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef3fb")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#24346b")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("LEADING", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d7deea")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fbfcff")]),
        ]))
        return table

    story.append(Paragraph("Summe je Mitarbeiter", section_style))
    employee_rows = [[p("Mitarbeiter"), p("Gesamtstunden"), p("Überstunden"), p("Gehalt")]]
    for name, minutes in sorted(by_employee.items(), key=lambda item: item[0].lower()):
        hours, overtime, salary = employee_payroll_values(name, minutes, employees_by_key)
        employee_rows.append([p(name), p(format_decimal(hours)), p(format_decimal(overtime)), p(format_money(salary))])
    if len(employee_rows) == 1:
        employee_rows.append([p("Keine Daten"), p(""), p(""), p("")])
    story.append(styled_table(employee_rows, [70 * mm, 35 * mm, 35 * mm, 38 * mm]))

    story.append(Paragraph("Summe je Einsatzort", section_style))
    location_rows = [[p("Einsatzort"), p("Stunden")]]
    for name, minutes in sorted(by_location.items(), key=lambda item: item[0].lower()):
        location_rows.append([p(name), p(format_decimal((minutes or 0) / 60))])
    if len(location_rows) == 1:
        location_rows.append([p("Keine Daten"), p("")])
    story.append(styled_table(location_rows, [120 * mm, 58 * mm]))

    story.append(Paragraph("Schichten je Mitarbeiter", section_style))
    for employee, employee_entries in sorted(entries_by_employee.items(), key=lambda item: item[0].lower()):
        employee_minutes = sum(entry["duration_minutes"] or 0 for entry in employee_entries)
        hours, overtime, salary = employee_payroll_values(employee, employee_minutes, employees_by_key)
        shift_rows = [[p("Datum"), p("Einsatzort"), p("Anfang"), p("Ende"), p("Stunden"), p("Vorkommnisse"), p("Bearbeitet")]]
        for entry in sorted(employee_entries, key=lambda item: (item["work_date"], item["start_time"], item["end_time"])):
            shift_rows.append([
                p(entry["work_date"]),
                p(entry["work_location"]),
                p(entry["start_time"]),
                p(entry["end_time"]),
                p(format_decimal((entry["duration_minutes"] or 0) / 60)),
                p(entry["note"] or ""),
                p("ja" if entry["edited"] else "nein"),
            ])
        employee_block = [
            Paragraph(
                f"{esc(employee)} - Gesamtstunden: {esc(format_decimal(hours))} - Überstunden: {esc(format_decimal(overtime))} - Gehalt: {esc(format_money(salary))}",
                section_style,
            ),
            styled_table(shift_rows, [22 * mm, 38 * mm, 18 * mm, 18 * mm, 20 * mm, 47 * mm, 15 * mm]),
        ]
        story.append(KeepTogether(employee_block))
    if not entries_by_employee:
        story.append(Paragraph("Keine Schichten für diesen Monat vorhanden.", normal_style))

    doc.build(story)
    return filename, out.getvalue(), "application/pdf"


def log_time_export(month, filename, sent_to, status, message, auto=False):
    con = db()
    con.execute(
        """
        INSERT INTO time_export_logs (export_month, filename, sent_to, status, message, auto, created_at, unternehmen_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (month, filename, sent_to, status, message, 1 if auto else 0, berlin_now().strftime("%d.%m.%Y %H:%M"), unternehmen_jetzt()),
    )
    con.commit()
    con.close()


def latest_time_export_log():
    con = db()
    row = con.execute("SELECT * FROM time_export_logs WHERE unternehmen_id=? ORDER BY id DESC LIMIT 1", (unternehmen_jetzt(),)).fetchone()
    con.close()
    return row


def auto_time_export_attempted(month):
    con = db()
    row = con.execute("SELECT id FROM time_export_logs WHERE export_month=? AND auto=1 AND unternehmen_id=? LIMIT 1", (month, unternehmen_jetzt())).fetchone()
    con.close()
    return bool(row)


def smtp_oeffnen(host, port):
    """Port 465 = SSL von Anfang an (Strato-Empfehlung), sonst STARTTLS (z. B. 587)."""
    if TEST_MODUS:
        # Im Testbetrieb geht keine Mail hinaus. Die aufrufenden Stellen
        # behandeln das wie einen fehlenden Mailzugang.
        raise RuntimeError("Testbetrieb: es werden keine echten E-Mails verschickt.")
    port = int(port or 587)
    if port == 465:
        return smtplib.SMTP_SSL(host, port, timeout=30)
    verbindung = smtplib.SMTP(host, port, timeout=30)
    verbindung.starttls()
    return verbindung


def versand_zugang(art):
    """Zugang für eine Mailart: das unter Einstellungen → Mailkonten gewählte Konto, sonst der Server-Versand (mail.env).
    -> (host, port, benutzer, passwort, absender) oder None (nicht eingerichtet)."""
    cfg = mab.versandkonto(art)
    if cfg:
        return cfg["smtp_host"], int(cfg.get("smtp_port", 465)), cfg["benutzer"], cfg["passwort"], cfg.get("absender") or cfg["benutzer"]
    if not smtp_is_configured():
        return None
    user = os.environ.get("SMTP_USER")
    return os.environ.get("SMTP_HOST"), int(os.environ.get("SMTP_PORT", "587") or 587), user, os.environ.get("SMTP_PASSWORD"), os.environ.get("SMTP_FROM", user)


def mail_empfaenger_lesen():
    """Empfänger der Server-Mails, an ihren bisherigen Speicherorten (Einstellungen bzw. Buchhaltung)."""
    settings = load_settings()
    con = bh.db()
    try:
        erinnerung = bh.einstellung(con, "erinnerung_an")
    finally:
        con.close()
    return {"tagesmail": settings.get("order_email_to", ""), "zeiten_export": settings.get("time_export_email", ""), "bh_erinnerung": erinnerung}


def mail_empfaenger_speichern(werte, wer=""):
    """Schreibt die Empfänger an dieselben Stellen zurück, die Versand und ältere Seiten lesen (keine zweite Datenhaltung)."""
    vorher = mail_empfaenger_lesen()
    settings = load_settings()
    if "tagesmail" in werte:
        settings["order_email_to"] = werte["tagesmail"]
    if "zeiten_export" in werte:
        settings["time_export_email"] = werte["zeiten_export"] or "info@opapeters.de"
    save_settings(settings)
    if "bh_erinnerung" in werte:
        con = bh.db()
        try:
            bh.setze_einstellung(con, "erinnerung_an", werte["bh_erinnerung"])
            con.commit()
        finally:
            con.close()
    nachher = mail_empfaenger_lesen()
    if nachher != vorher:
        sich.protokollieren(wer, "mailkonten", "empfaenger", "Empfänger der Mails geändert", json.dumps(vorher, ensure_ascii=False),
                            json.dumps(nachher, ensure_ascii=False))


def versand_bereit(art):
    return versand_zugang(art) is not None


def mail_verschicken(art, msg):
    """Verschickt ``msg`` für eine Mailart (setzt den Absender passend zum gewählten Konto). Wirft bei jedem Fehler."""
    zugang = versand_zugang(art)
    if not zugang:
        raise RuntimeError("E-Mail-Versand ist auf dem Server nicht eingerichtet.")
    host, port, user, passwort, absender = zugang
    del msg["From"]
    msg["From"] = absender
    with smtp_oeffnen(host, port) as smtp:
        smtp.login(user, passwort)
        smtp.send_message(msg)


def abholerinnerung_senden(an, betreff, text, seite):
    """Eine Abholerinnerung verschicken. Wirft bei jedem Fehler."""
    msg = EmailMessage()
    msg["Subject"] = betreff
    msg["To"] = an
    msg.set_content(text)
    msg.add_alternative(seite, subtype="html")
    mail_verschicken("abholerinnerung", msg)


def send_time_export_email(month, filename, data, content_type):
    settings = load_settings()
    recipient = (settings.get("time_export_email") or "info@opapeters.de").strip()
    if not (versand_bereit("zeiten_export") and recipient):
        raise RuntimeError("SMTP-Daten oder Empfängeradresse sind nicht vollständig konfiguriert.")
    msg = EmailMessage()
    msg["Subject"] = f"Zeiterfassung {month}"
    msg["To"] = recipient
    msg.set_content(f"Der Monats-Export der Zeiterfassung für {month} befindet sich im Anhang.")
    if content_type == "application/pdf":
        msg.add_attachment(data, maintype="application", subtype="pdf", filename=filename)
    elif "spreadsheet" in content_type:
        msg.add_attachment(data, maintype="application", subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=filename)
    else:
        msg.add_attachment(data, maintype="text", subtype="csv", filename=filename)
    mail_verschicken("zeiten_export", msg)
    return recipient


def read_text_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def push_public_pem():
    return (os.environ.get("PUSH_VAPID_PUBLIC_KEY") or read_text_file(os.environ.get("PUSH_VAPID_PUBLIC_KEY_FILE", "/etc/opa-peters/push_public.pem"))).strip()


def push_private_pem():
    return (os.environ.get("PUSH_VAPID_PRIVATE_KEY") or read_text_file(os.environ.get("PUSH_VAPID_PRIVATE_KEY_FILE", "/etc/opa-peters/push_private.pem"))).strip()


def push_private_key_for_webpush():
    configured_file = os.environ.get("PUSH_VAPID_PRIVATE_KEY_FILE", "/etc/opa-peters/push_private.pem")
    if configured_file and os.path.exists(configured_file):
        return configured_file
    return push_private_pem()


def push_contact_email():
    contact = (os.environ.get("PUSH_CONTACT_EMAIL") or "mailto:info@opapeters.de").strip()
    return contact if ":" in contact else f"mailto:{contact}"


def push_public_application_key():
    public_pem = push_public_pem()
    if not public_pem:
        return ""
    try:
        from cryptography.hazmat.primitives import serialization
        key = serialization.load_pem_public_key(public_pem.encode("utf-8"))
        numbers = key.public_numbers()
        raw = b"\x04" + int(numbers.x).to_bytes(32, "big") + int(numbers.y).to_bytes(32, "big")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    except Exception:
        return ""


def push_is_configured():
    return bool(push_public_application_key() and push_private_pem())


def push_konfig():
    """Push-Einstellungen für die Benachrichtigungszentrale (AP12). Im Testbetrieb wird nur simuliert (keine echten Sendungen)."""
    if TEST_MODUS:
        return {"simulation": True, "konfiguriert": False, "oeffentlich": push_public_application_key()}
    paar = psl.pruefen(push_public_pem(), push_private_key_for_webpush())
    return {"simulation": False, "konfiguriert": push_is_configured() and paar["status"] == "ok", "oeffentlich": push_public_application_key(),
            "privat": push_private_key_for_webpush(), "kontakt": push_contact_email(), "paar": paar}


def push_subscription_count(enabled_only=True):
    """Anzahl der Geräte mit Push (AP12: Geräte gehören jetzt zu einer Person und liegen in bn_geraete)."""
    try:
        con = db()
        n = con.execute("SELECT COUNT(*) FROM bn_geraete" + (" WHERE aktiv=1" if enabled_only else "")).fetchone()[0]
        con.close()
        return n
    except sqlite3.Error:
        return 0


def send_push_notification(payload):
    """AP12: Der frühere Rundruf an ALLE Geräte mit Klartext (Kundennamen, Nachrichtentexte, Mitarbeiter, Dauer) ist abgeschafft.
    Push läuft nur noch über die Benachrichtigungszentrale: je Person, nach Recht und Einstellung, mit festem neutralem Text.
    Diese Funktion stößt nur noch einen Abgleich an und sendet selbst nichts."""
    bn.anstossen()
    return {"sent": 0, "failed": 0, "disabled": 0, "configured": push_is_configured(), "hinweis": "Push läuft über die Benachrichtigungszentrale (AP12)."}


def send_time_entry_push(*args, **kwargs):
    return send_push_notification({})


def send_order_push(*args, **kwargs):
    return send_push_notification({})


def send_push_test_notification():
    return send_push_notification({})


_auto_export_sperre = threading.Lock()


def maybe_run_auto_time_export():
    # AP02: unter einer Sperre, damit zwei gleichzeitige Anfragen den
    # Monatsexport nicht zweimal verschicken.
    if not _auto_export_sperre.acquire(blocking=False):
        return
    try:
        _auto_time_export_lauf()
    finally:
        _auto_export_sperre.release()


def _auto_time_export_lauf():
    # AP11: Es wird nichts mehr automatisch an Dritte verschickt (Auftrag: „Keine automatische Übermittlung an den Steuerberater“).
    # Der alte Monatsversand enthielt außerdem Gehälter aus den Einstellungen. Der Export für den Steuerberater entsteht jetzt unter
    # Personal → Personalexport, ausdrücklich ausgelöst und mit Rechteprüfung. Der alte Versand bleibt im Code, ist aber abgeschaltet.
    return
    now = berlin_now()
    last_day = calendar.monthrange(now.year, now.month)[1]
    if now.day != last_day or now.hour < 23 or (now.hour == 23 and now.minute < 55):
        return
    month = now.strftime("%Y-%m")
    if auto_time_export_attempted(month):
        return
    filename, data, content_type = build_time_export(month)
    try:
        recipient = send_time_export_email(month, filename, data, content_type)
        log_time_export(month, filename, recipient, "gesendet", "Automatischer Export wurde versendet.", auto=True)
        settings = load_settings()
        settings["last_auto_time_export_month"] = month
        settings["last_auto_time_export_status"] = f"gesendet am {berlin_now().strftime('%d.%m.%Y %H:%M')}"
        save_settings(settings)
    except Exception as exc:
        log_time_export(month, filename, load_settings().get("time_export_email", ""), "fehlgeschlagen", str(exc), auto=True)
        settings = load_settings()
        settings["last_auto_time_export_month"] = month
        settings["last_auto_time_export_status"] = f"fehlgeschlagen am {berlin_now().strftime('%d.%m.%Y %H:%M')}: {exc}"
        save_settings(settings)


def send_pdf_email_if_configured(order, pdf_filename):
    """Versendet die PDF optional per SMTP, wenn SMTP-Daten und Empfänger-Adresse gesetzt sind."""
    settings = load_settings()
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    central_email = (settings.get("order_email_to") or os.environ.get("CENTRAL_EMAIL") or "").strip()
    sender = os.environ.get("SMTP_FROM", smtp_user or central_email or "")
    if not (smtp_host and smtp_user and smtp_password and central_email and sender):
        return False

    msg = EmailMessage()
    msg["Subject"] = f"Interne Bestellung {order['order_number']} - {order['location']}"
    msg["From"] = sender
    msg["To"] = central_email
    msg.set_content(
        f"Eine neue interne Bestellung wurde erstellt.\n\n"
        f"Bestellnummer: {order['order_number']}\n"
        f"Standortzugang: {order.get('buyer_group', '')}\n"
        f"Standort: {order['location']}\n"
        f"Besteller: {order['ordered_by']}\n"
        f"Datum: {order['created_at']}\n\n"
        f"Die PDF-Bestellung befindet sich im Anhang."
    )
    with open(os.path.join(ORDER_DIR, pdf_filename), "rb") as f:
        msg.add_attachment(f.read(), maintype="application", subtype="pdf", filename=pdf_filename)
    if order.get("order_image_filename"):
        image_path = os.path.join(ORDER_IMAGE_DIR, order["order_image_filename"])
        if os.path.exists(image_path):
            ext = os.path.splitext(image_path)[1].lower().lstrip(".") or "jpeg"
            subtype = "jpeg" if ext in ["jpg", "jpeg"] else ext
            with open(image_path, "rb") as f:
                msg.add_attachment(f.read(), maintype="image", subtype=subtype, filename=order["order_image_filename"])

    with smtp_oeffnen(smtp_host, smtp_port) as smtp:
        smtp.login(smtp_user, smtp_password)
        smtp.send_message(msg)
    return True


def read_order_pdf_data(pdf_filename):
    path = os.path.join(ORDER_DIR, os.path.basename(pdf_filename or ""))
    if os.path.exists(path):
        with open(path, "rb") as f:
            return f.read()
    order = get_order_by_pdf_filename(pdf_filename)
    if order and order["pdf_data"]:
        return bytes(order["pdf_data"])
    cached = get_cached_pdf_file(pdf_filename)
    if cached:
        return cached
    if order:
        items = [dict(item) for item in get_order_items(order["id"])]
        order_dict = dict(order)
        regenerated = create_pdf(order_dict, items)
        regenerated_path = os.path.join(ORDER_DIR, regenerated)
        if os.path.exists(regenerated_path):
            with open(regenerated_path, "rb") as f:
                data = f.read()
            con = db()
            con.execute("UPDATE orders SET pdf_data=? WHERE id=?", (data, order["id"]))
            con.commit()
            con.close()
            return data
    return None


def create_pdf(order, items):
    filename = f"bestellung_{order['order_number']}.pdf"
    path = os.path.join(ORDER_DIR, filename)
    doc = SimpleDocTemplate(path, pagesize=A4, rightMargin=14 * mm, leftMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    table_text = ParagraphStyle("A4TableText", parent=styles["BodyText"], fontSize=8.5, leading=10.5, wordWrap="CJK")
    table_head = ParagraphStyle("A4TableHead", parent=table_text, fontName="Helvetica-Bold")
    story = []

    story.append(Paragraph("Interne Bestellung", styles["Title"]))
    story.append(Spacer(1, 6 * mm))
    meta = [
        ["Bestellnummer", order["order_number"]],
        ["Datum / Uhrzeit", order["created_at"]],
        ["Standortzugang", order.get("buyer_group", "")],
        ["Standort", order["location"]],
        ["Besteller", order["ordered_by"]],
    ]
    if order.get("note"):
        meta.append(["Bemerkung", order["note"]])
    if order.get("order_image_filename"):
        meta.append(["Bild zur Bestellung", "im Adminbereich gespeichert"])
    meta_rows = [[pdf_text(label, table_head), pdf_text(value, table_text)] for label, value in meta]
    t = Table(meta_rows, colWidths=[38 * mm, 136 * mm], repeatRows=0, splitByRow=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(t)
    story.append(Spacer(1, 8 * mm))

    grouped = {}
    for item in items:
        grouped.setdefault(item["source"] or "Ohne Bezugsquelle", []).append(item)

    for source in sorted(grouped.keys(), key=lambda x: x.lower()):
        story.append(Paragraph(f"Bezugsquelle: {esc(source)}", styles["Heading2"]))
        data = [pdf_table_row(["Produkt", "Kategorie", "Gebindegröße", "Menge"], table_head)]
        for item in sorted(grouped[source], key=lambda x: ((x.get("category") or "").lower(), x["product_name"].lower())):
            data.append(pdf_table_row([item["product_name"], item.get("category") or "Allgemein", item["package_size"], str(item["quantity"])], table_text))
        table = Table(data, colWidths=[76 * mm, 38 * mm, 46 * mm, 14 * mm], repeatRows=1, splitByRow=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ALIGN", (3, 1), (3, -1), "RIGHT"),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 7 * mm))

    doc.build(story)
    return filename


def create_combined_order_pdf(orders):
    combined = {}
    order_rows = []
    note_rows = []
    for order in sorted(orders, key=lambda o: ((o["location"] or "").lower(), o["created_at"] or "", o["order_number"] or "")):
        order_rows.append([order["created_at"], order["order_number"], order["location"], order["ordered_by"]])
        if (order["note"] or "").strip():
            note_rows.append([order["created_at"], order["order_number"], order["location"], order["note"]])
        for item in get_order_items(order["id"]):
            key = (
                order["location"] or "Ohne Standort",
                item["source"] or "Ohne Bezugsquelle",
                item["product_name"] or "",
                item["category"] or "Allgemein",
                item["package_size"] or "",
            )
            combined.setdefault(
                key,
                {
                    "location": key[0],
                    "source": key[1],
                    "product_name": key[2],
                    "category": key[3],
                    "package_size": key[4],
                    "quantity": 0,
                },
            )
            combined[key]["quantity"] += int(item["quantity"] or 0)

        number = berlin_now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4].upper()
    filename = f"gesamtbestellung_{number}.pdf"
    path = os.path.join(ORDER_DIR, filename)
    doc = SimpleDocTemplate(path, pagesize=A4, rightMargin=14 * mm, leftMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    table_text = ParagraphStyle("A4CombinedTableText", parent=styles["BodyText"], fontSize=7.6, leading=9.2, wordWrap="CJK")
    table_head = ParagraphStyle("A4CombinedTableHead", parent=table_text, fontName="Helvetica-Bold")
    note_text = ParagraphStyle("A4CombinedNoteText", parent=table_text, textColor=colors.red, fontName="Helvetica-Bold")
    note_head = ParagraphStyle("A4CombinedNoteHead", parent=note_text, fontName="Helvetica-Bold")
    story = [
        Paragraph("Gesamtbestellung", styles["Title"]),
        Spacer(1, 5 * mm),
        Paragraph(f"Erstellt am: {berlin_now().strftime('%d.%m.%Y %H:%M')}", styles["Normal"]),
        Paragraph(f"Zusammengefasste Bestellungen: {len(orders)}", styles["Normal"]),
        Spacer(1, 7 * mm),
        Paragraph("Ausgewählte Einzelbestellungen", styles["Heading2"]),
    ]
    order_data = [pdf_table_row(["Datum", "Bestellnr.", "Standort", "Besteller"], table_head)] + [pdf_table_row(row, table_text) for row in order_rows]
    order_table = Table(order_data, colWidths=[34 * mm, 40 * mm, 50 * mm, 50 * mm], repeatRows=1, splitByRow=1)
    order_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(order_table)
    if note_rows:
        story.extend([Spacer(1, 5 * mm), Paragraph("Bemerkungen aus den Einzelbestellungen", styles["Heading2"])])
        note_data = [pdf_table_row(["Datum", "Bestellnr.", "Standort", "Bemerkung"], note_head)] + [pdf_table_row(row, note_text) for row in note_rows]
        note_table = Table(note_data, colWidths=[34 * mm, 38 * mm, 42 * mm, 60 * mm], repeatRows=1, splitByRow=1)
        note_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.mistyrose),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.red),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(note_table)
    story.extend([Spacer(1, 7 * mm), Paragraph("Addierte Produktmengen", styles["Heading2"])])
    by_location = {}
    for item in combined.values():
        if item["quantity"] > 0:
            by_location.setdefault(item["location"], {}).setdefault(item["source"], []).append(item)
    for location in sorted(by_location.keys(), key=lambda value: value.lower()):
        story.append(Paragraph(f"Standort: {esc(location)}", styles["Heading2"]))
        for source in sorted(by_location[location].keys(), key=lambda value: value.lower()):
            story.append(Paragraph(f"Bezugsquelle: {esc(source)}", styles["Heading3"]))
            item_rows = [
                [item["category"], item["product_name"], item["package_size"], str(item["quantity"])]
                for item in sorted(by_location[location][source], key=lambda x: (x["category"].lower(), x["product_name"].lower(), x["package_size"].lower()))
            ]
            item_data = [pdf_table_row(["Kategorie", "Produkt", "Gebinde", "Menge"], table_head)] + [pdf_table_row(row, table_text) for row in item_rows]
            item_table = Table(item_data, colWidths=[36 * mm, 82 * mm, 42 * mm, 14 * mm], repeatRows=1, splitByRow=1)
            item_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(item_table)
            story.append(Spacer(1, 5 * mm))
        story.append(Spacer(1, 3 * mm))
    doc.build(story)
    return filename


ADMIN_NAV = [
    # (Adresse, Name, Symbol, zugehörige Seiten, nur am PC)
    ("/admin", "Übersicht", "🏠", ["/admin"], False),
    ("/admin/orders", "Interne Bestellungen", "🧾", ["/admin/orders", "/admin/einkauf", "/admin/bestellungen", "/admin/bestellungen/standortliste", "/admin/bestellungen/pins"], False),
    ("/admin/kundenbestellungen", "Kundenaufträge", "🛒", ["/admin/kundenbestellungen", "/admin/kundenbestellung", "/admin/kundenbestellungen/kalender", "/admin/auftraege", "/admin/auftrag", "/admin/offene-punkte", "/admin/auftraege/mails", "/admin/auftraege/vorlagen"], False),
    ("/admin/produktion", "Produktion", "🍨", ["/admin/produktion", "/admin/produktion/aufgabe", "/admin/produktion/neu", "/admin/produktion/auftrag", "/admin/produktion/rueckgaben", "/admin/produktion/regeln", "/admin/produktion/uebernahme"], False),
    ("/admin/kalender", "Kalender", "📅", ["/admin/kalender"], False),
    ("/admin/shop", "Onlineshop", "🛍️", ["/admin/shop", "/admin/shop/produkt", "/admin/shop/regeln", "/admin/shop/geraete", "/admin/shop/bestellungen", "/admin/shop/mengen", "/admin/shop/aktionen", "/admin/shop/verkaufsaktion", "/admin/shop/abgleich", "/admin/shop/erinnerung"], False),
    ("/admin/messages", "Nachrichten", "✉️", ["/admin/messages"], False),
    ("/admin/products", "Sortiment", "📦", ["/admin/products", "/admin/edit-product", "/admin/categories", "/admin/import", "/admin/preisliste", "/admin/artikel", "/admin/artikel/detail", "/admin/lieferanten", "/admin/lieferanten/detail", "/admin/stammdaten/pruefliste"], True),
    ("/admin/personal", "Personal", "👥", ["/admin/personal", "/admin/personal/person", "/admin/personal/uebernahme", "/admin/personal/freigaben", "/admin/personal/zeit", "/admin/personal/zeiten", "/admin/personal/urlaub", "/admin/personal/konto", "/admin/personal/lohn", "/admin/personal/export", "/admin/personal/statistik", "/admin/time", "/admin/employees", "/admin/task-report"], False),
    ("/admin/aufgaben", "Aufgaben", "✅", ["/admin/aufgaben", "/admin/cockpit-content"], False),
    ("/admin/kalkulation", "Kalkulation", "🧮", ["/admin/kalkulation", "/admin/kalkulation/rezept", "/admin/kalkulation/preise", "/admin/kalkulation/auswirkungen", "/admin/rezepte", "/admin/rezepte/blatt", "/admin/rechnungen"], True),
    ("/admin/buchhaltung", "Buchhaltung", "📒", ["/admin/buchhaltung"], True),
    ("/admin/locations", "Standorte", "📍", ["/admin/locations", "/admin/location", "/admin/visibility", "/admin/inventur"], True),
    ("/admin/sicherung", "Sicherheit", "🔒", ["/admin/sicherung", "/admin/benutzer", "/admin/geraete", "/admin/sitzungen", "/admin/unternehmen", "/admin/protokoll", "/admin/zwei-faktor"], True),
    ("/admin/benachrichtigungen", "Benachrichtigungen", "🔔", ["/admin/benachrichtigungen"], False),
    ("/admin/settings", "Einstellungen", "⚙️", ["/admin/settings", "/admin/mehr"], True),
    ("/admin/mehr", "Mehr", "☰", ["/admin/mehr", "/admin/kalkulation", "/admin/kalkulation/rezept", "/admin/kalkulation/preise", "/admin/kalkulation/auswirkungen", "/admin/rezepte", "/admin/rezepte/blatt", "/admin/rechnungen", "/admin/buchhaltung", "/admin/products", "/admin/edit-product", "/admin/categories", "/admin/import", "/admin/locations", "/admin/location", "/admin/inventur", "/admin/settings", "/admin/sicherung", "/admin/benutzer", "/admin/geraete", "/admin/sitzungen", "/admin/unternehmen", "/admin/protokoll"], None),
]


NAV_GRUPPEN = [
    ("Tagesgeschäft", ["/admin", "/admin/kundenbestellungen", "/admin/orders", "/admin/produktion", "/admin/kalender", "/admin/aufgaben", "/admin/messages"]),
    ("Unternehmen", ["/admin/shop", "/admin/products", "/admin/kalkulation", "/admin/personal", "/admin/buchhaltung", "/admin/locations"]),
    ("Verwaltung", ["/admin/benachrichtigungen", "/admin/settings", "/admin/sicherung"]),
]


def ap02_warnungen():
    """Kurze Warnungen für die Übersicht: Sicherung, offene Standorte, Konten."""
    hinweise = []
    try:
        zustand = sic.status()
        if zustand["verschluesselung_problem"]:
            hinweise.append(
                f'<b>Sicherung nicht verschlüsselt möglich:</b> '
                f'{esc(zustand["verschluesselung_problem"])} '
                '<a href="/admin/sicherung">Jetzt ansehen</a>'
            )
        elif zustand["warnung"]:
            hinweise.append(
                f'<b>Datensicherung:</b> {esc(zustand["warnung"])} '
                '<a href="/admin/sicherung">Jetzt ansehen</a>'
            )
        for text in zustand.get("schluessel_kritisch") or []:
            hinweise.append(f'<b>KRITISCH – Wiederherstellungsschlüssel fehlt:</b> {esc(text)} <a href="/admin/sicherung">Jetzt ansehen</a>')
        if zustand["extern_status"] == "fehlgeschlagen":
            hinweise.append(
                f'<b>Externe Sicherung fehlgeschlagen:</b> {esc(zustand["extern_warnung"])} '
                '<a href="/admin/sicherung">Jetzt ansehen</a>'
            )
        elif zustand["extern_status"] == "nicht_eingerichtet":
            hinweise.append(
                '<b>Externe Sicherung noch offen:</b> es gibt noch keinen zweiten Ort '
                'außerhalb des Servers. '
                '<a href="/admin/sicherung">Jetzt ansehen</a>'
            )
    except Exception:
        pass
    if notzugang_problem():
        hinweise.append("<b>Notfallzugang abgeschaltet:</b> " + esc(notzugang_hinweis()))
    if not OEFFENTLICHE_ADRESSE:
        hinweise.append(
            "<b>Öffentliche Serveradresse nicht eingerichtet:</b> "
            + ("der eingetragene Wert ist keine gültige Adresse. "
               if OEFFENTLICHE_ADRESSE_EINGABE else "")
            + "Ohne sie gilt als Schutz gegen fremde Formulare nur das "
              "Sicherheitsmerkmal, nicht zusätzlich die Herkunft. Einzutragen als "
              "<code>PUBLIC_BASE_URL</code> (siehe docs/ZUGANGSDATEN.md)."
        )
    try:
        ohne = [l["name"] for l in get_locations() if not l.get("password")]
        if ohne:
            hinweise.append(
                "<b>Standorte ohne Passwort:</b> " + esc(", ".join(ohne))
                + " – diese Standorte sind gesperrt, bis ein Passwort hinterlegt ist. "
                '<a href="/admin/locations">Standorte öffnen</a>'
            )
    except Exception:
        pass
    try:
        if sich.benutzer_anzahl() == 0:
            hinweise.append(
                "<b>Noch kein persönliches Konto.</b> Solange die gemeinsame "
                "Admin-PIN genutzt wird, ist nicht nachvollziehbar, wer etwas "
                'geändert hat. <a href="/admin/benutzer">Konto anlegen</a>'
            )
    except Exception:
        pass
    if not hinweise:
        return ""
    return '<div class="error box"><ul>' + "".join(
        f"<li>{h}</li>" for h in hinweise
    ) + "</ul></div>"


def admin_meldungen(msg="", error=""):
    html_parts = []
    if msg:
        html_parts.append(f'<div class="vw-meldung ok" role="status">{esc(msg)}</div>')
    if error:
        html_parts.append(f'<div class="vw-meldung fehler" role="alert">{esc(error)}</div>')
    return "".join(html_parts)


AKTIV_ATTR = ' aria-current="page"'


def admin_kopf(titel, unter="", aktionen="", reiter=None, aktiv=""):
    """Einheitlicher Seitenkopf der Verwaltung mit optionalen Reitern."""
    reiter_html = ""
    if reiter:
        reiter_html = '<div class="vw-reiter" role="navigation" aria-label="Bereiche">' + "".join(
            f'<a href="{esc(href)}"{AKTIV_ATTR if key == aktiv else ""}>{esc(label)}</a>'
            for key, label, href in reiter
        ) + "</div>"
    return f"""
    <header class="vw-kopf">
        <div class="vw-kopf-text">
            <h2>{esc(titel)}</h2>
            {f'<p>{unter}</p>' if unter else ''}
        </div>
        {f'<div class="vw-kopf-aktionen">{aktionen}</div>' if aktionen else ''}
    </header>
    {reiter_html}
    """


SORTIMENT_REITER = [
    ("produkte", "Produkte", "/admin/products"),
    ("artikel", "Artikel und Preise", "/admin/artikel"),
    ("lieferanten", "Lieferanten", "/admin/lieferanten"),
    ("pruefliste", "Prüfliste", "/admin/stammdaten/pruefliste"),
    ("preisliste", "Preisliste", "/admin/preisliste"),
    ("kategorien", "Warengruppen", "/admin/categories"),
    ("import", "Import", "/admin/import"),
]
TEAM_REITER = [
    ("aufgaben", "Aufgaben & Aufträge", "/admin/aufgaben"),
    ("personal", "Personal", "/admin/personal"),
]
BESTELL_REITER = [
    ("offen", "Offen", "/admin/orders"),
    ("einkauf", "Einkaufslisten", "/admin/einkauf"),
    ("uebersicht", "Übersicht & Quellen", "/admin/bestellungen"),
    ("standortlisten", "Standortlisten", "/admin/bestellungen/standortliste"),
    ("erledigt", "Erledigt", "/admin/orders?ansicht=erledigt"),
    ("rechnung", "Rechnungsstellung", "/admin/orders?ansicht=rechnung"),
    ("pins", "PINs", "/admin/bestellungen/pins"),
]


TEST_BAND = (
    '<div style="background:#b3261e;color:#fff;padding:6px 12px;font-weight:600;'
    'text-align:center;position:sticky;top:0;z-index:999">TESTBETRIEB – '
    'nicht die echten Daten. Keine Mails, kein Push, keine Schnittstellen.</div>'
)


ICONS = {
    "/admin": "M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10",
    "/admin/orders": "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
    "/admin/kundenbestellungen": "M3 4h3l2 12h10l2-8H7M10 20a1 1 0 100-2 1 1 0 000 2zM17 20a1 1 0 100-2 1 1 0 000 2z",
    "/admin/shop": "M5 8h14l-1 12H6zM9 8V6a3 3 0 016 0v2",
    "/admin/messages": "M4 5h16v11H9l-5 4zM8 9h8M8 12h5",
    "/admin/products": "M12 3l9 5v8l-9 5-9-5V8zM3 8l9 5 9-5M12 13v8",
    "/admin/time": "M9 11a3 3 0 100-6 3 3 0 000 6zM3 20c0-3 3-5 6-5s6 2 6 5M16 5a3 3 0 010 6M18 15c2 .5 3 2.200 3 5",
    "/admin/kalkulation": "M6 3h12v18H6zM9 7h6M9 12h2M13 12h2M9 16h2M13 16h2",
    "/admin/buchhaltung": "M5 3h11a3 3 0 013 3v15H8a3 3 0 01-3-3zM9 8h6M9 12h6",
    "/admin/locations": "M12 21s7-6 7-12a7 7 0 10-14 0c0 6 7 12 7 12zM12 11a2.500 2.500 0 100-5 2.500 2.500 0 000 5z",
    "/admin/sicherung": "M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6zM9 12l2 2 4-4",
    "/admin/settings": "M12 15a3 3 0 100-6 3 3 0 000 6zM19 12a7 7 0 00-.1-1.200l2-1.500-2-3.400-2.300 1a7 7 0 00-2-1.200L14.300 3h-4l-.3 2.700a7 7 0 00-2 1.200l-2.300-1-2 3.400 2 1.500A7 7 0 005 12a7 7 0 00.1 1.200l-2 1.500 2 3.400 2.300-1a7 7 0 002 1.200l.3 2.700h4l.3-2.700a7 7 0 002-1.200l2.300 1 2-3.400-2-1.500c.1-.4.100-.8.100-1.200z",
    "/admin/produktion": "M7 11a5 5 0 0110 0zM8 11l4 10 4-10M9.500 14.500l3 1M10.500 17.500l2.500.8",
    "/admin/kalender": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
    "/admin/aufgaben": "M5 12l4 4 10-10M5 20h14",
    "/admin/personal": "M9 11a3 3 0 100-6 3 3 0 000 6zM3 20c0-3 3-5 6-5s6 2 6 5M17 6a3 3 0 010 6M20 20c0-2-1-3.500-3-4",
    "/admin/benachrichtigungen": "M6 16V11a6 6 0 0112 0v5l2 2H4zM10 20a2 2 0 004 0",
    "/cockpit": "M3 11l9-8 9 8M5 10v10h14V10",
    "/": "M3 4h3l2 12h10l2-8H7",
    "/time": "M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2",
    "/inventur": "M9 4h6l1 2h3v15H5V6h3zM9 12l2 2 4-4",
    "/messages/select": "M4 5h16v11H9l-5 4z",
    "/meine-bestellungen": "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
}


def symbol(adresse):
    d = ICONS.get(adresse, "M5 12h14")
    return f'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="{d}"/></svg>'


def admin_zaehler():
    """Zahlen für Navigation und Glocke – dieselben wie bisher, je Anfrage einmal."""
    if getattr(_ANFRAGE, "zaehler", None) is not None:
        return _ANFRAGE.zaehler
    _ANFRAGE.zaehler = _admin_zaehler_berechnen()
    return _ANFRAGE.zaehler


def _admin_zaehler_berechnen():
    try:
        ungelesen = count_unread_messages("admin")
        offene = len([o for o in get_orders() if not o["completed_at"]])
    except Exception:
        ungelesen = offene = 0
    try:
        kunden = kb.kennzahlen()["offen"]
    except Exception:
        kunden = 0
    return {"/admin/orders": offene, "/admin/messages": ungelesen, "/admin/kundenbestellungen": kunden}


def nav_recht(href):
    """Das Recht, das eine Verwaltungsseite tatsächlich verlangt – oder leer, wenn die Seite keines prüft (dann bleibt der Menüpunkt sichtbar)."""
    if href in AP02_SEITEN and AP02_SEITEN[href][1]:
        return AP02_SEITEN[href][1]
    handler = getattr(_ANFRAGE, "handler", None)
    return (handler.ap05_recht_fuer(href) if handler is not None else "") or next(iter(zugs.altseiten_recht(href)), "")     # AP13: auch die älteren Seiten


def nav_erlaubt(href):
    """Darf das angemeldete Konto diese Verwaltungsseite öffnen? (gleiche Prüfung wie bisher im Menü)"""
    handler = getattr(_ANFRAGE, "handler", None)
    if handler is None:
        return True
    recht = nav_recht(href)
    if href.split("?")[0] in vst.SEITEN:
        recht = AP04_RECHT                       # Artikel- und Lieferantenseiten prüfen dieses Recht selbst (Pflicht auch im Menü)
    if recht and not handler.darf(recht):
        return False
    try:
        if handler.ap09_rechte_fehlen(href):
            return False
    except Exception:
        pass
    return True


def admin_nav_html():
    """Seitenleiste: die acht Hauptbereiche (navigation.py); der aktuelle Bereich zeigt seine Unterpunkte."""
    return nav8.seitenleiste_html(getattr(_ANFRAGE, "pfad", ""), nav_erlaubt, admin_zaehler(), symbol)


FILTER_SEITEN = ("/admin", "/admin/aufgaben")


def admin_leiste():
    """Obere Leiste der Verwaltung: Unternehmen, Standortfilter, Suche, Glocke, Profil."""
    zaehler = admin_zaehler()
    firma = esc(mand.name_von(unternehmen_jetzt()) or mand.STAMM_NAME)
    pfad = getattr(_ANFRAGE, "pfad", "")
    filter_html = ""
    if pfad in FILTER_SEITEN:
        aktuell = getattr(_ANFRAGE, "standort_filter", "")
        optionen = '<option value="">Alle Standorte</option>' + "".join(
            f'<option value="{esc(l["id"])}"{" selected" if l["id"] == aktuell else ""}>{esc(l["name"])}</option>'
            for l in get_locations()
        )
        filter_html = (
            '<label class="leiste-feld"><span>Standort</span>'
            '<select aria-label="Standort filtern" onchange="var v=this.value;location.href=location.pathname+(v?\'?standort=\'+encodeURIComponent(v):\'\')">'
            + optionen + '</select></label>'
        )
    eintraege = [
        ("/admin/orders", "Offene interne Bestellungen"),
        ("/admin/kundenbestellungen", "Neue Kundenaufträge"),
        ("/admin/messages", "Ungelesene Nachrichten"),
    ]
    handler = getattr(_ANFRAGE, "handler", None)
    eintraege = [(h, t) for h, t in eintraege if not (nav_recht(h) and handler is not None and not handler.darf(nav_recht(h)))]
    gesamt = sum(zaehler.get(h, 0) for h, _ in eintraege)
    zeilen = "".join(
        f'<a href="{h}"><span>{esc(t)}</span><b>{zaehler[h]}</b></a>' for h, t in eintraege if zaehler.get(h)
    ) or '<p class="leer">Nichts Neues.</p>'
    zahl = f'<span class="zahl">{gesamt if gesamt < 100 else "99+"}</span>' if gesamt else ""
    name = esc(getattr(_ANFRAGE, "person_name", "") or "Verwaltung")
    rolle = esc(getattr(_ANFRAGE, "person_rolle", "") or "")
    anfang = esc((getattr(_ANFRAGE, "person_name", "") or "V")[:1].upper())
    erlaubt = not (nav_recht("/admin/settings") and handler is not None and not handler.darf(nav_recht("/admin/settings")))
    einstellungen_link = '<a href="/admin/settings">Einstellungen</a>' if erlaubt else ""
    return f"""
    <header class="leiste">
      <label for="navtoggle" class="leiste-menue" aria-label="Menü öffnen"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h16"/></svg></label>
      <label class="leiste-feld"><span>Unternehmen</span>
        <select aria-label="Unternehmen" disabled title="Weitere Unternehmen sind gesperrt – verwaltet wird nur {firma}"><option>{firma}</option></select></label>
      {filter_html}
      {vap12.leiste_suche()}
      <div class="leiste-rechts">
        {vap12.glocke(handler, zeilen if handler is not None and handler.ist_notzugang() else "")}
        <details class="profil"><summary><span class="avatar">{anfang}</span><span>{name}</span></summary>
          <div class="leiste-menue-box"><div class="person"><b>{name}</b><small>{rolle}</small></div>
            {einstellungen_link}<a href="/admin/zwei-faktor">Zwei-Faktor-Anmeldung</a><a href="/admin/sitzungen">Meine Sitzungen</a><a href="/admin/logout">Abmelden</a></div></details>
      </div>
    </header>"""


def standort_nav_html(buyer_key, location):
    eintraege = [("/cockpit", "Tagesübersicht", [])]
    if location_can_order(location):
        eintraege.append(("/", "Bestellen", []))
    eintraege.append(("/meine-bestellungen", "Bestellsuche", []))
    if location_can_time(location):
        eintraege.append(("/standort/zeit", "Zeiten", []))
    try:
        if inventur_offen_fuer(buyer_key):
            eintraege.append(("/inventur", "Inventur", ["punkt"]))
    except Exception:
        pass
    ungelesen = count_unread_messages("location", buyer_key)
    eintraege.append(("/messages/select", "Nachrichten", ["punkt"] if ungelesen else []))
    return "".join(
        f'<a href="{h}" data-match="{h}">{symbol(h)}<span>{esc(t)}</span>'
        + ('<span class="nav-dot" aria-label="neu"></span>' if "punkt" in f else "") + "</a>"
        for h, t, f in eintraege
    )


def standort_unten_html(buyer_key, location):
    try:
        inv = bool(inventur_offen_fuer(buyer_key))
    except Exception:
        inv = False
    return nav8.standort_untenleiste_html(getattr(_ANFRAGE, "pfad", ""), location_can_time(location), location_can_order(location),
                                          count_unread_messages("location", buyer_key), inv, symbol)


def page(title, body, admin=False, buyer_key=None):
    kopf = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="theme-color" content="{THEME_COLOR}">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="{APP_SHORT_NAME}">
<link rel="manifest" href="/manifest.json">
<link rel="icon" href="/static/icons/icon-192.png">
<link rel="apple-touch-icon" href="/static/icons/icon-192.png">
<link rel="stylesheet" href="/static/style.css?v={ASSET_VERSION}">
<link rel="stylesheet" href="/static/design.css?v={ASSET_VERSION}">
</head>
"""
    fuss = f"""
<button id="installApp" class="install-app" hidden>App installieren</button>
<div id="iosInstallHelp" class="install-help" hidden>
  <div class="install-help-card">
    <button type="button" class="install-help-close" aria-label="Schließen">×</button>
    <h2>App zum Home-Bildschirm hinzufügen</h2>
    <p>Auf iPhone und iPad öffnest du unten das Teilen-Symbol und wählst danach <strong>Zum Home-Bildschirm</strong>.</p>
    <p class="muted">Danach erscheint das Bestellsystem wie eine App auf dem Home-Bildschirm.</p>
  </div>
</div>
<script>
(function(){{var p=location.pathname;document.querySelectorAll('.seite-nav a, .standort-tabs a').forEach(function(a){{var h=a.getAttribute('href');var m=(a.getAttribute('data-match')||'').split(' ').filter(Boolean);var treffer=m.length?m.some(function(x){{return x==='/admin'?p==='/admin':x==='/'?p==='/':(p===x||p.indexOf(x+'/')===0||p.indexOf(x+'-')===0);}}):(h===p);if(treffer){{a.setAttribute('aria-current','page');}}}});}})();
</script>
<script src="/static/suche.js?v={ASSET_VERSION}"></script>
<script src="/static/globalsuche.js?v={ASSET_VERSION}" defer></script>
<script src="/static/app.js?v={ASSET_VERSION}" defer></script>
<script src="/static/bedienung.js?v={ASSET_VERSION}" defer></script>
</body>
</html>"""
    band = TEST_BAND if TEST_MODUS else ""
    marke_bild = '<img src="/static/icons/opa-peters-logo.png" alt="Opa Peters">'
    if admin:
        innen = f"""<body class="vw mit-seitenleiste">
{band}
<input type="checkbox" id="navtoggle" class="navtoggle" aria-hidden="true" tabindex="-1">
<div class="shell">
<aside class="seite" aria-label="Hauptnavigation">
  <a class="seite-marke" href="/admin">{marke_bild}<span>OPA PETERS<small>Zentrale</small></span></a>
  <div class="seite-nav" role="navigation" aria-label="Bereiche">{admin_nav_html()}</div>
  <div class="seite-fuss"><span>{esc(mand.STAMM_NAME)}<br>Schwarzenbek · Büchen</span><button type="button" class="seite-einklappen" id="navEinklappen" aria-label="Menü ein- oder ausklappen" aria-pressed="false" title="Menü ein- oder ausklappen"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg></button></div>
</aside>
<label for="navtoggle" class="seite-schleier" aria-label="Menü schließen"></label>
<div class="shell-haupt">
{admin_leiste()}
{nav8.bereichsleiste_html(getattr(_ANFRAGE, "pfad", ""), nav_erlaubt, admin_zaehler())}
<main>{body}</main>
</div>
</div>
{nav8.untere_leiste_html(getattr(_ANFRAGE, "pfad", ""), nav_erlaubt, admin_zaehler(), symbol)}"""
    elif buyer_key:
        location = find_location(buyer_key)
        innen = f"""<body class="standort">
{band}
<header class="standort-kopf">{marke_bild}<div class="titel">{esc(location["name"])}<small>Opa Peters · Standort</small></div>
<div class="rechts"><a class="abmelden" href="/logout">Abmelden</a></div></header>
<div class="standort-tabs" role="navigation" aria-label="Standortbereiche">{standort_nav_html(buyer_key, location)}</div>
<main class="standort-haupt">{body}</main>
{standort_unten_html(buyer_key, location)}"""
    else:
        innen = f"""<body class="offen">
{band}
<div class="offen-kopf">{marke_bild}<span>OPA PETERS</span></div>
<div class="offen-nav"><a href="/login">Standort-Anmeldung</a><a href="/admin/login">Verwaltung</a></div>
<main>{body}</main>"""
    return (kopf + innen + fuss).encode("utf-8")


def admin_menu():
    return ""


def _altes_admin_menu():
    unread_messages = count_unread_messages("admin")
    open_orders = len([order for order in get_orders() if not order["completed_at"]])
    def badge(count):
        return f'<span class="nav-dot" aria-label="{count} neu"></span>' if count else ""
    groups = [
        ("Sortiment", "shop", [
            ("/admin", "Produkte", "P"),
            ("/admin/categories", "Kategorien", "K"),
            ("/admin/import", "Import", "I"),
            ("/admin/visibility", "Sichtbarkeit", "V"),
        ]),
        ("Bestellung & Cockpit", "orders", [
            ("/admin/orders", f"Bestellungen{badge(open_orders)}", "B"),
            ("/admin/cockpit-content", "Aufträge & Aufgaben", "A"),
            ("/admin/messages", f"Nachrichten{badge(unread_messages)}", "N"),
        ]),
        ("Personal", "people", [
            ("/admin/personal/freigaben", "Arbeitszeitfreigaben", "Z"),
            ("/admin/personal", "Mitarbeiter", "M"),
            ("/admin/personal/statistik", "Aufgabenstatistik", "R"),
        ]),
        ("System", "system", [
            ("/admin/locations", "Standorte", "S"),
            ("/admin/settings", "Einstellungen", "E"),
            ("/admin/logout", "Admin Logout", "X"),
        ]),
    ]
    links = []
    for title, group_class, items in groups:
        group_links = "".join(
            f'<a class="button admin-nav-{group_class} {"logout-button" if href.endswith("/logout") else ""}" href="{href}"><span class="nav-icon" aria-hidden="true">{icon}</span><span>{label}</span></a>'
            for href, label, icon in items
        )
        links.append(f'<div class="admin-menu-group admin-menu-{group_class}"><strong>{title}</strong><div>{group_links}</div></div>')
    links = "".join(links)
    return """
    <details class="admin-mobile-menu">
        <summary>Admin-Menü</summary>
        <div class="admin-mobile-links">
            {links}
        </div>
    </details>
    <section class="admin-menu">
        {links}
    </section>
    """.format(links=links)



# ---------------------------------------------------------------- Buchhaltung: Mail + Monatserinnerung
def mail_senden(an, betreff, text, art="bh_erinnerung"):
    """Einfache Text-Mail über das für ``art`` gewählte Konto (Einstellungen → Mailkonten). -> (ok, fehlertext)"""
    if TEST_MODUS:
        return False, "Testbetrieb: es werden keine echten E-Mails verschickt."
    if not versand_bereit(art):
        return False, "E-Mail-Versand ist auf dem Server nicht eingerichtet."
    msg = EmailMessage()
    msg["Subject"] = betreff
    msg["To"] = an
    msg.set_content(text)
    try:
        mail_verschicken(art, msg)
        return True, ""
    except Exception as fehler:
        return False, str(fehler)[:200]


MONATSNAMEN = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]


def bh_erinnerung_text(monat):
    """Kurzer Stand eines Monats für die Erinnerung -> (betreff, zeilen, alles_gut)"""
    z = dict(bh.monats_zahlen(monat))
    con = bh.db()
    z["belege_neu"] = con.execute("SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='neu'", (monat,)).fetchone()[0]
    z["unsicher"] = con.execute("SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0]
    z["portal"] = con.execute("SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status='portal'", (monat,)).fetchone()[0]
    con.close()
    name = f"{MONATSNAMEN[int(monat[5:]) - 1]} {monat[:4]}"
    zeilen = []
    if not z.get("gesamt"):
        zeilen.append("• Der Kontoauszug fehlt noch – bitte hochladen (Buchhaltung → Kontoauszüge).")
    if z.get("offen"):
        zeilen.append(f"• {z['offen']} Zahlung(en) ohne Beleg.")
    if z.get("vorschlag"):
        zeilen.append(f"• {z['vorschlag']} Vorschlag/Vorschläge warten auf ein kurzes OK.")
    if z.get("belege_neu"):
        zeilen.append(f"• {z['belege_neu']} neue Belege noch nicht geprüft.")
    if z.get("unsicher"):
        zeilen.append(f"• Bei {z['unsicher']} Dokument(en) ist unklar, ob es eine Rechnung ist – bitte kurz ansehen.")
    if z.get("portal"):
        zeilen.append(f"• {z['portal']} Rechnung(en) liegen nur im Kundenportal und müssen heruntergeladen werden.")
    alles_gut = not zeilen
    betreff = f"Buchhaltung {name}: " + ("alles bereit für den Export ✓" if alles_gut else f"{len(zeilen)} Punkt(e) offen")
    return betreff, zeilen, alles_gut


def bh_monatserinnerung():
    """Läuft einmal am Tag. Ab dem 3. des Monats einmalig Mail + Push für den Vormonat."""
    heute = bh.jetzt()
    if heute.day < 3:
        return
    vormonat = (heute.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    con = bh.db()
    schon = bh.einstellung(con, f"erinnerung_{vormonat}")
    abgeschlossen = con.execute("SELECT 1 FROM monate WHERE monat=? AND abgeschlossen_am IS NOT NULL AND abgeschlossen_am != ''", (vormonat,)).fetchone()
    hat_daten = con.execute("SELECT 1 FROM belege WHERE substr(datum,1,7)=? UNION SELECT 1 FROM buchungen WHERE substr(datum,1,7)=? LIMIT 1", (vormonat, vormonat)).fetchone()
    if schon or abgeschlossen or not hat_daten:
        con.close()
        return
    bh.setze_einstellung(con, f"erinnerung_{vormonat}", bh.jetzt_text())
    con.commit()
    con.close()
    betreff, zeilen, alles_gut = bh_erinnerung_text(vormonat)
    basis = os.environ.get("PUBLIC_BASE_URL", "https://bestellung.opapeters.de").rstrip("/")
    link = f"{basis}/admin/buchhaltung/export?monat={vormonat}" if alles_gut else f"{basis}/admin/buchhaltung?monat={vormonat}"
    text = ("Hallo,\n\n" + ("alle Zahlungen haben einen Beleg. Der Monat kann exportiert werden."
                          if alles_gut else "für den letzten Monat ist noch Folgendes offen:\n\n" + "\n".join(zeilen))
            + f"\n\nDirekt hier weitermachen:\n{link}\n\nDein Bestellsystem")
    con = bh.db()
    an = (bh.einstellung(con, "erinnerung_an") or load_settings().get("time_export_email") or "").strip()
    con.close()
    if an and email_sieht_gueltig_aus(an):
        ok, fehler = mail_senden(an, betreff, text, "bh_erinnerung")
        con = bh.db()
        bh.protokolliere(con, "erinnerung", f"{vormonat}: Mail an {an} " + ("gesendet" if ok else f"fehlgeschlagen ({fehler})"))
        if not ok:
            bh.setze_einstellung(con, f"erinnerung_{vormonat}", "")  # morgen nochmal versuchen
        con.commit()
        con.close()
    try:
        send_push_notification({"title": betreff, "body": " ".join(z.lstrip("• ") for z in zeilen)[:180] or "Bereit für den Export.",
                                "url": link.replace(basis, ""), "tag": f"buchhaltung-{vormonat}",
                                "icon": "/static/icons/icon-192.png", "badge": "/static/icons/icon-192.png"})
    except Exception:
        pass

# ---------------------------------------------------------------- Bestellungen: eine Sammel-Mail am Tag
TAGESMAIL_STUNDE = 6
WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def bestellungen_vom_tag(tag):
    """Alle Bestellungen eines Kalendertags (tag = date), älteste zuerst."""
    con = db()
    zeilen = con.execute(
        "SELECT id, order_number, location, ordered_by, buyer_group, note, pdf_filename, order_image_filename, created_at "
        "FROM orders WHERE unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
    con.close()
    treffer = [o for o in zeilen if parse_order_created_at(o["created_at"]).date() == tag]
    return sorted(treffer, key=lambda o: parse_order_created_at(o["created_at"]))


def tageszusammenfassung_bauen(tag):
    """-> (betreff, text, anhaenge[(name, bytes, maintype, subtype)]) oder None, wenn es keine Bestellungen gab."""
    orders = bestellungen_vom_tag(tag)
    if not orders:
        return None
    tag_text = f"{WOCHENTAGE[tag.weekday()]}, {tag.strftime('%d.%m.%Y')}"
    teile = [f"Guten Morgen,\n\nhier sind alle Bestellungen von {tag_text}: {len(orders)} Bestellung(en).\n"]
    haendler = {}
    for o in orders:
        items = get_order_items(o["id"])
        uhr = parse_order_created_at(o["created_at"]).strftime("%H:%M")
        teile.append(f"\n— {o['location']} · {uhr} Uhr · {o['ordered_by']} · Nr. {o['order_number']}")
        if (o["note"] or "").strip():
            teile.append(f"  Notiz: {o['note'].strip()}")
        for it in items:
            teile.append(f"  {it['quantity']} × {it['product_name']} ({it['package_size']})")
            h = haendler.setdefault(it["source"] or "Ohne Bezugsquelle", {})
            key = (it["product_name"], it["package_size"])
            eintrag = h.setdefault(key, {"menge": 0, "orte": {}})
            eintrag["menge"] += int(it["quantity"] or 0)
            eintrag["orte"][o["location"]] = eintrag["orte"].get(o["location"], 0) + int(it["quantity"] or 0)
    teile.append("\n\nZUSAMMEN NACH HÄNDLER")
    for name in sorted(haendler):
        teile.append(f"\n{name}")
        for (produkt, gebinde), e in sorted(haendler[name].items()):
            orte = ", ".join(f"{ort} {m}" for ort, m in e["orte"].items())
            teile.append(f"  {e['menge']} × {produkt} ({gebinde}) – {orte}")
    # Anhänge: alle Bestell-PDFs (+ Fotos), insgesamt höchstens ~18 MB
    anhaenge, groesse, weggelassen = [], 0, 0
    for o in orders:
        daten = None
        pfad = os.path.join(ORDER_DIR, o["pdf_filename"] or "")
        if o["pdf_filename"] and os.path.exists(pfad):
            with open(pfad, "rb") as f:
                daten = f.read()
        else:
            con = db()
            r = con.execute("SELECT pdf_data FROM orders WHERE id=? AND unternehmen_id=?", (o["id"], unternehmen_jetzt())).fetchone()
            con.close()
            daten = r["pdf_data"] if r and r["pdf_data"] else None
        liste = [(o["pdf_filename"], daten, "application", "pdf")] if daten else []
        if o["order_image_filename"]:
            bild = os.path.join(ORDER_IMAGE_DIR, o["order_image_filename"])
            if os.path.exists(bild):
                ext = os.path.splitext(bild)[1].lower().lstrip(".") or "jpeg"
                with open(bild, "rb") as f:
                    liste.append((o["order_image_filename"], f.read(), "image", "jpeg" if ext in ("jpg", "jpeg") else ext))
        for a in liste:
            if groesse + len(a[1]) > 18 * 1024 * 1024:
                weggelassen += 1
                continue
            groesse += len(a[1])
            anhaenge.append(a)
    teile.append("\n\nDie einzelnen Bestellungen hängen als PDF an." + (f" ({weggelassen} Anhang/Anhänge waren zu groß und fehlen – sie liegen im Bestellsystem.)" if weggelassen else ""))
    basis = os.environ.get("PUBLIC_BASE_URL", "https://bestellung.opapeters.de").rstrip("/")
    teile.append(f"\nAlle Bestellungen im System: {basis}/admin/orders\n\nDein Bestellsystem")
    betreff = f"Bestellungen {tag_text}: {len(orders)} Bestellung(en)"
    return betreff, "\n".join(teile), anhaenge


def tageszusammenfassung_senden(tag):
    """-> (ok, text)"""
    settings = load_settings()
    an = (settings.get("order_email_to") or os.environ.get("CENTRAL_EMAIL") or "").strip()
    if not versand_bereit("tagesmail"):
        return False, "E-Mail-Versand ist auf dem Server nicht eingerichtet."
    if not email_sieht_gueltig_aus(an):
        return False, "Keine gültige Adresse für Bestellungen eingetragen."
    inhalt = tageszusammenfassung_bauen(tag)
    if inhalt is None:
        return True, f"Am {tag.strftime('%d.%m.%Y')} gab es keine Bestellungen – keine Mail nötig."
    betreff, text, anhaenge = inhalt
    msg = EmailMessage()
    msg["Subject"] = betreff
    msg["To"] = an
    msg.set_content(text)
    for name, daten, haupt, unter in anhaenge:
        msg.add_attachment(daten, maintype=haupt, subtype=unter, filename=name)
    try:
        mail_verschicken("tagesmail", msg)
    except Exception as fehler:
        return False, f"Senden fehlgeschlagen: {str(fehler)[:150]}"
    return True, f"Zusammenfassung an {an} gesendet."


def tagesmail_uhr_starten():
    """Hintergrund-Uhr: täglich ab 6 Uhr (Berlin) einmal die Bestellungen des Vortags verschicken."""
    import threading
    import time as _time

    def schleife():
        while True:
            try:
                jetzt_b = berlin_now()
                gestern = (jetzt_b - timedelta(days=1)).date()
                settings = load_settings()
                if jetzt_b.hour >= TAGESMAIL_STUNDE and settings.get("tagesmail_zuletzt") != gestern.isoformat():
                    ok, text = tageszusammenfassung_senden(gestern)
                    print(f"Tages-Mail Bestellungen {gestern}: {text}")
                    if ok:
                        settings = load_settings()
                        settings["tagesmail_zuletzt"] = gestern.isoformat()
                        save_settings(settings)
            except Exception as fehler:
                print(f"Tages-Mail Fehler: {fehler}")
            _time.sleep(300)

    threading.Thread(target=schleife, name="tagesmail", daemon=True).start()

# =================================================================
#   KALKULATION (Einkaufspreise, Rezepte, Zielmarge)
# =================================================================
# Einheiten rechnet seit AP04 zentral ``stammdaten.py`` (exakte Dezimalrechnung).
# Die frühere Zuordnung für die bestehenden Rezepte bleibt unverändert erhalten.
EINHEIT_AUSWAHL = [("kg", "kg"), ("g", "g"), ("l", "l"), ("ml", "ml"), ("st", "Stück")]
BASIS_NAME = {"kg": "kg", "l": "l", "st": "Stück"}


def einheit_basis(einheit):
    """'g' -> ('kg', 0.001). Unbekannt -> (None, 0)."""
    return stam.einheit_basis_alt(einheit)


def einheit_text(einheit):
    """'st' -> 'Stück', 'kg' -> 'kg'. Fuer die Anzeige auf Rezeptblatt und Co."""
    schluessel = str(einheit or "").strip().lower()
    if schluessel in ("st", "stk", "stueck", "stück", "pg", "kt"):
        return "Stück"
    return einheit or ""


def menge_in_basis(menge, einheit):
    basis, faktor = einheit_basis(einheit)
    if not basis:
        return (None, 0.0)
    return (basis, float(menge or 0) * faktor)


def gebinde_aus_text(text):
    """Rät Inhalt und Einheit aus der Gebindegröße, z. B. 'EI 13 KG' -> (13.0, 'kg')."""
    roh = str(text or "").replace(",", ".")
    treffer = re.findall(r"(\d+(?:\.\d+)?)\s*([A-Za-zÄÖÜäöüß]+)", roh)
    letzte = None
    for zahl, wort in treffer:
        basis, faktor = einheit_basis(wort)
        if basis:
            letzte = (float(zahl) * faktor, basis)
    if letzte:
        return letzte
    zahl = re.search(r"(\d+(?:\.\d+)?)", roh)
    if zahl:
        return (float(zahl.group(1)), "st")
    return (1.0, "st")


def kalk_init():
    con = db()
    add_column_if_missing(con, "products", "artikelnummer", "TEXT")
    add_column_if_missing(con, "products", "einkaufspreis", "REAL")
    add_column_if_missing(con, "products", "inhalt_menge", "REAL")
    add_column_if_missing(con, "products", "inhalt_einheit", "TEXT")
    add_column_if_missing(con, "products", "preis_stand", "TEXT")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS rezepte (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            menge REAL NOT NULL DEFAULT 1,
            einheit TEXT NOT NULL DEFAULT 'l',
            portionen REAL NOT NULL DEFAULT 0,
            verkaufspreis REAL NOT NULL DEFAULT 0,
            mwst REAL NOT NULL DEFAULT 7,
            faktor REAL,
            aktiv INTEGER NOT NULL DEFAULT 1,
            notiz TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS rezept_zutaten (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rezept_id INTEGER NOT NULL,
            product_id INTEGER,
            menge REAL NOT NULL DEFAULT 0,
            einheit TEXT NOT NULL DEFAULT 'kg',
            FOREIGN KEY(rezept_id) REFERENCES rezepte(id)
        );
        """
    )
    add_column_if_missing(con, "rezepte", "menge_auto", "INTEGER NOT NULL DEFAULT 1")
    # Inhalt einmalig aus der Gebindegröße vorbelegen, damit nichts leer startet
    offen = con.execute("SELECT id, package_size FROM products WHERE inhalt_menge IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
    for p in offen:
        menge, einheit = gebinde_aus_text(p["package_size"])
        con.execute("UPDATE products SET inhalt_menge=?, inhalt_einheit=? WHERE id=? AND unternehmen_id=?", (menge, einheit, p["id"], unternehmen_jetzt()))
    con.commit()
    con.close()


def kalk_standardfaktor():
    try:
        wert = float(load_settings().get("kalk_faktor") or 0)
    except (TypeError, ValueError):
        wert = 0.0
    return wert if wert > 0 else 4.0


def kalk_standardfaktor_speichern(wert):
    einstellungen = load_settings()
    einstellungen["kalk_faktor"] = max(1.0, float(wert or 0))
    save_settings(einstellungen)


def produkt_basispreis(produkt):
    """Einkaufspreis je kg / l / Stück. -> (preis, basis) oder (None, basis)."""
    preis = produkt["einkaufspreis"] if produkt["einkaufspreis"] is not None else None
    menge = produkt["inhalt_menge"] or 0
    basis = (produkt["inhalt_einheit"] or "").lower() or None
    if preis is None or menge <= 0 or not basis:
        return (None, basis)
    return (preis / menge, basis)


def rezept_laden(rezept_id):
    """AP09: Rezept und Zutaten des aktuellen Unternehmens (Logik in ``kalkulation.py``)."""
    con = db()
    try:
        rezept = kalk.rezept_holen(con, unternehmen_jetzt(), rezept_id)
        if not rezept:
            return None, []
        return rezept, kalk.zutaten_holen(con, unternehmen_jetzt(), rezept_id)
    finally:
        con.close()


def rezept_rechnen(rezept, zutaten, standardfaktor=None):
    """Rechnet eine Sorte durch (``kalkulation.rechnen_aus``): zentrale Einheitenumrechnung, netto, ohne 0-€-Preise."""
    con = db()
    try:
        return kalk.rechnen_aus(con, unternehmen_jetzt(), rezept, zutaten, standardfaktor if standardfaktor else kalk_standardfaktor())
    finally:
        con.close()


def alle_rezepte_rechnen(nur_aktive=False):
    con = db()
    try:
        return kalk.alle_rechnen(con, unternehmen_jetzt(), load_settings(), nur_aktive)
    finally:
        con.close()


def preisliste_zeilen_lesen(uploaded_file):
    """Liest CSV oder Excel roh ein: Liste von Dicts mit den Spaltenüberschriften der Datei."""
    name = (uploaded_file.filename or "").lower()
    if name.endswith(".xlsx"):
        try:
            from openpyxl import load_workbook
        except Exception as exc:
            raise RuntimeError("Für Excel-Dateien bitte openpyxl installieren.") from exc
        wb = load_workbook(io.BytesIO(uploaded_file.content), read_only=True, data_only=True)
        rows = list(wb.active.iter_rows(values_only=True))
        if not rows:
            return []
        kopf = [str(c or "").strip() for c in rows[0]]
        return [dict(zip(kopf, ["" if c is None else str(c) for c in zeile])) for zeile in rows[1:]]
    if name.endswith(".csv") or name.endswith(".txt"):
        roh = uploaded_file.content or b""
        try:
            text = roh.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = roh.decode("latin-1", errors="replace")
        kopfzeile = text.splitlines()[0] if text.strip() else ""
        # Deutsche Exporte trennen mit Semikolon; Komma erst, wenn sonst nichts passt
        trenner = max((";", "\t", "|"), key=kopfzeile.count)
        if kopfzeile.count(trenner) == 0:
            trenner = "," if kopfzeile.count(",") else ";"
        return [dict(zeile) for zeile in csv.DictReader(io.StringIO(text), delimiter=trenner)]
    raise RuntimeError("Bitte eine CSV- oder Excel-Datei (.xlsx) auswählen.")


def spalte_finden(kopfzeilen, begriffe, belegt=()):
    """Sucht die Spalte je Begriff in der Reihenfolge der Begriffe – der genaueste zuerst."""
    for b in begriffe:
        for spalte in kopfzeilen:
            if spalte in belegt:
                continue
            if b in normalize_text_key(spalte):
                return spalte
    return None


def preisliste_uebernehmen(zeilen):
    """Ordnet Preiszeilen den Produkten zu: erst Artikelnummer, dann Name. -> (gesetzt, offen)"""
    if not zeilen:
        return (0, [])
    kopf = list(zeilen[0].keys())
    sp_nr = spalte_finden(kopf, ["artikelnummer", "artikelnr", "artnr", "artikelno", "nummer", "nr"])
    sp_preis = spalte_finden(kopf, ["einkaufspreis", "ekpreis", "preis", "einkauf", "netto", "betrag"], (sp_nr,))
    sp_inhalt = spalte_finden(kopf, ["inhalt", "gebinde", "vpe", "menge"], (sp_nr, sp_preis))
    sp_name = spalte_finden(kopf, ["artikelbezeichnung", "produktname", "bezeichnung", "produkt", "name", "artikel"],
                            (sp_nr, sp_preis, sp_inhalt))
    if not sp_preis or not (sp_nr or sp_name):
        raise RuntimeError("In der Datei fehlt eine Preisspalte oder eine Spalte mit Artikelnummer bzw. Produktname.")

    con = db()
    produkte = con.execute("SELECT id, name, artikelnummer, package_size, inhalt_menge, inhalt_einheit FROM products WHERE unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
    nach_nr, nach_name = {}, {}
    for p in produkte:
        if p["artikelnummer"]:
            nach_nr.setdefault(str(p["artikelnummer"]).strip().lstrip("0") or "0", p["id"])
        nach_name.setdefault(normalize_text_key(p["name"]), p["id"])

    heute = berlin_now().date().isoformat()
    gesetzt, offen = 0, []
    for zeile in zeilen:
        preis = parse_decimal(zeile.get(sp_preis), 0.0)
        nummer = str(zeile.get(sp_nr) or "").strip() if sp_nr else ""
        bezeichnung = str(zeile.get(sp_name) or "").strip() if sp_name else ""
        if preis <= 0 or not (nummer or bezeichnung):
            continue
        pid = nach_nr.get(nummer.lstrip("0") or "0") if nummer else None
        if not pid and bezeichnung:
            pid = nach_name.get(normalize_text_key(bezeichnung))
        if not pid:
            offen.append(f"{nummer + ' ' if nummer else ''}{bezeichnung}".strip())
            continue
        con.execute("UPDATE products SET einkaufspreis=?, preis_stand=? WHERE id=?", (preis, heute, pid))
        if nummer:
            con.execute("UPDATE products SET artikelnummer=COALESCE(NULLIF(artikelnummer,''), ?) WHERE id=?", (nummer, pid))
        if sp_inhalt:
            menge, einheit = gebinde_aus_text(zeile.get(sp_inhalt))
            if menge > 0:
                con.execute("UPDATE products SET inhalt_menge=?, inhalt_einheit=? WHERE id=?", (menge, einheit, pid))
        gesetzt += 1
    con.commit()
    con.close()
    return (gesetzt, offen)


def geld(wert):
    if wert is None:
        return "–"
    return f"{wert:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def zahl_kurz(wert):
    if wert is None:
        return ""
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return str(wert)
    if abs(zahl - round(zahl)) < 0.001:
        return str(int(round(zahl)))
    return f"{zahl:.3f}".rstrip("0").rstrip(".").replace(".", ",")


def faktor_text(wert):
    if not wert:
        return "–"
    return (f"{wert:.1f}".rstrip("0").rstrip(".").replace(".", ",") or "0") + "×"


def einheit_auswahl(feldname, aktuell):
    aktuell = (aktuell or "").lower()
    optionen = "".join(
        f'<option value="{wert}"{" selected" if wert == aktuell else ""}>{esc(label)}</option>'
        for wert, label in EINHEIT_AUSWAHL)
    return f'<select name="{feldname}" aria-label="Einheit">{optionen}</select>'

# =================================================================
#   HÄNDLER, ARTIKELNUMMERN UND PREISLISTEN-IMPORT
# =================================================================
# Jedes Produkt hat eine eigene Hausnummer (OP-xxxxxx), die sich nie ändert.
# Die Artikelnummern der Händler stehen in produkt_haendler – je Händler eine
# Zeile mit Nummer, Preis und Gebinde. Gerechnet wird mit dem günstigsten.
IMPORT_DIR = os.path.join(DATA_DIR, "importe")
HAUSNUMMER_PRAEFIX = "OP-"
AEHNLICH_AB = 0.55          # darunter gilt ein Name als unbekannt
AEHNLICH_VORSCHLAEGE = 3    # so viele Kandidaten je Rückfrage


def hausnummer_erzeugen(con):
    """Zufällige, im System noch nicht vorhandene Hausnummer."""
    for _ in range(200):
        nummer = HAUSNUMMER_PRAEFIX + str(100000 + uuid.uuid4().int % 900000)
        if not con.execute("SELECT 1 FROM products WHERE artikelnummer=? AND unternehmen_id=?", (nummer, unternehmen_jetzt())).fetchone():
            return nummer
    return HAUSNUMMER_PRAEFIX + uuid.uuid4().hex[:8].upper()


def ap09_artikel_anlegen(con, uid, name, package_size, kategorie, lieferant, benutzer):
    """AP09: neuer Artikel aus einer Rechnungsposition. Unsichtbar für Standorte, bis die Verwaltung ihn freigibt.
    Der Preis kommt erst beim bewussten Übernehmen (über ``stammdaten.bezugszeile_speichern``)."""
    menge, einheit = gebinde_aus_text(package_size)
    cur = con.execute(
        "INSERT INTO products (name, package_size, category, source, visible_to, created_at, inhalt_menge, inhalt_einheit, artikelnummer, unternehmen_id, active) "
        "VALUES (?, ?, ?, ?, '', ?, ?, ?, ?, ?, 1)",
        (name, package_size, kategorie, lieferant, datetime.now().isoformat(timespec="seconds"), menge, einheit or "kg", hausnummer_erzeugen(con), uid))
    return cur.lastrowid


def ist_hausnummer(nummer):
    return str(nummer or "").upper().startswith(HAUSNUMMER_PRAEFIX)


def haendler_init():
    os.makedirs(IMPORT_DIR, exist_ok=True)
    con = db()
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS produkt_haendler (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            haendler TEXT NOT NULL,
            artikelnummer TEXT,
            einkaufspreis REAL,
            inhalt_menge REAL,
            inhalt_einheit TEXT,
            preis_stand TEXT,
            unternehmen_id INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(product_id) REFERENCES products(id)
        );
        CREATE INDEX IF NOT EXISTS idx_ph_produkt ON produkt_haendler(product_id);
        CREATE INDEX IF NOT EXISTS idx_ph_nummer ON produkt_haendler(haendler, artikelnummer);
        """
    )
    # Einmalige Umstellung: vorhandene Nummern sind Händlernummern und wandern um
    offen = con.execute(
        "SELECT id, source, artikelnummer, einkaufspreis, inhalt_menge, inhalt_einheit, preis_stand "
        "FROM products WHERE artikelnummer IS NULL OR artikelnummer NOT LIKE ?",
        (HAUSNUMMER_PRAEFIX + "%",),
    ).fetchall()
    for p in offen:
        hat_zeile = con.execute("SELECT 1 FROM produkt_haendler WHERE product_id=? AND unternehmen_id=?", (p["id"], unternehmen_jetzt())).fetchone()
        if not hat_zeile and (p["artikelnummer"] or p["einkaufspreis"] is not None):
            con.execute(
                "INSERT INTO produkt_haendler (product_id, haendler, artikelnummer, einkaufspreis, inhalt_menge, inhalt_einheit, preis_stand) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (p["id"], (p["source"] or "Unbekannt").strip(), (p["artikelnummer"] or "").strip() or None,
                 p["einkaufspreis"], p["inhalt_menge"], p["inhalt_einheit"], p["preis_stand"]),
            )
        con.execute("UPDATE products SET artikelnummer=? WHERE id=?", (hausnummer_erzeugen(con), p["id"]))
    con.commit()
    con.close()


# ---------------------------------------------------------------- Preis je Produkt
def haendler_zeilen(product_id):
    con = db()
    zeilen = con.execute(
        "SELECT * FROM produkt_haendler WHERE product_id=? AND unternehmen_id=? ORDER BY haendler COLLATE NOCASE", (product_id, unternehmen_jetzt())
    ).fetchall()
    con.close()
    return zeilen


def zeile_je_basis(zeile):
    """Preis je kg/l/Stück einer Händlerzeile -> (preis, basis) oder (None, None). Exakt gerechnet (AP04)."""
    info = stam.einheit_info(zeile["inhalt_einheit"])
    if zeile["einkaufspreis"] is None or not info or info[0] == stam.GEBINDE:
        return (None, None)
    basis = stam.BASIS[info[0]]
    try:
        return (float(stam.preis_je(zeile["einkaufspreis"], zeile["inhalt_menge"], zeile["inhalt_einheit"], basis)), basis)
    except (stam.EinheitenFehler, ValueError):
        return (None, None)


def produkt_preis_neu_berechnen(con, product_id):
    """Setzt den günstigsten vergleichbaren Händlerpreis als wirksamen Preis (AP04: in stammdaten.py)."""
    return stam.wirksamen_preis_neu(con, unternehmen_jetzt(), product_id)


def haendlerpreis_setzen(con, product_id, haendler, artikelnummer=None, preis=None,
                         inhalt_menge=None, inhalt_einheit=None, stand=None, benutzer="", herkunft="manuell"):
    """Der einzige Weg, einen Einkaufspreis zu ändern: prüft, schreibt die Historie, rechnet neu (AP04)."""
    return stam.bezugszeile_speichern(
        con, unternehmen_jetzt(), product_id, haendler, artikelnummer=artikelnummer, preis=preis,
        inhalt_menge=inhalt_menge, inhalt_einheit=inhalt_einheit, stand=stand, benutzer=benutzer, herkunft=herkunft)


# ---------------------------------------------------------------- Namensvergleich
WORT_MUELL = {"kg", "g", "gr", "l", "li", "ltr", "ml", "st", "stk", "stueck", "kt", "pg", "ei", "sa", "ds", "bt",
              "fl", "ka", "ki", "karton", "packung", "beutel", "eimer", "dose", "sack", "inkl", "lizenzierte",
              "serviceverpackung", "ewk", "gebuehr", "und", "mit", "ohne", "fuer", "je", "der", "die", "das"}


def namens_schluessel(text):
    return normalize_text_key(text)


def namens_woerter(text):
    roh = normalize_text_key_mit_leerzeichen(text)
    return {w for w in roh.split() if len(w) > 1 and w not in WORT_MUELL}


def normalize_text_key_mit_leerzeichen(text):
    text = (text or "").strip().lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(alt, neu)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def zahlen_aus(text):
    return set(re.findall(r"\d+(?:[.,]\d+)?", normalize_text_key_mit_leerzeichen(text).replace(" ", "")))


def aehnlichkeit(a, b):
    """0 bis 1. Wortüberschneidung und Zeichenfolge zusammen, Zahlen zählen extra."""
    wa, wb = namens_woerter(a), namens_woerter(b)
    if not wa or not wb:
        return 0.0
    gemeinsam = len(wa & wb)
    dice = (2 * gemeinsam) / (len(wa) + len(wb))
    folge = SequenceMatcher(None, normalize_text_key(a), normalize_text_key(b)).ratio()
    wert = 0.65 * dice + 0.35 * folge
    za, zb = zahlen_aus(a), zahlen_aus(b)
    if za and zb and not (za & zb):
        wert -= 0.15          # andere Größe oder Sorte -> eher nicht dasselbe
    return max(0.0, min(1.0, wert))


# ---------------------------------------------------------------- Import vorbereiten
def preisliste_pruefen(zeilen, haendler):
    """Ordnet jede Zeile der Datei zu. -> Liste von Vorgängen für die Vorschau."""
    if not zeilen:
        raise RuntimeError("Die Datei enthält keine Zeilen.")
    kopf = list(zeilen[0].keys())
    sp_nr = spalte_finden(kopf, ["artikelnummer", "artikelnr", "artnr", "artikelno", "nummer", "nr"])
    sp_preis = spalte_finden(kopf, ["einkaufspreis", "ekpreis", "preis", "einkauf", "netto", "betrag"], (sp_nr,))
    sp_inhalt = spalte_finden(kopf, ["inhalt", "gebinde", "vpe", "menge"], (sp_nr, sp_preis))
    sp_name = spalte_finden(kopf, ["artikelbezeichnung", "produktname", "bezeichnung", "produkt", "name", "artikel"],
                            (sp_nr, sp_preis, sp_inhalt))
    if not sp_name and not sp_nr:
        raise RuntimeError("In der Datei fehlt eine Spalte mit Produktname oder Artikelnummer.")
    if not sp_preis:
        raise RuntimeError("In der Datei fehlt eine Preisspalte.")

    con = db()
    produkte = con.execute(
        "SELECT id, name, package_size, source, artikelnummer FROM products WHERE deleted_at IS NULL AND unternehmen_id=?",
        (unternehmen_jetzt(),)
    ).fetchall()
    nach_haus = {p["artikelnummer"]: p for p in produkte if p["artikelnummer"]}
    nach_name = {}
    for p in produkte:
        nach_name.setdefault(namens_schluessel(p["name"]), p)
    haendler_nummern = {
        (z["artikelnummer"] or ""): z["product_id"]
        for z in con.execute("SELECT artikelnummer, product_id FROM produkt_haendler WHERE unternehmen_id=? AND (haendler=? OR lieferant_id="
                    "(SELECT id FROM stamm_lieferanten WHERE unternehmen_id=? AND schluessel=?))",
                    (unternehmen_jetzt(), haendler, unternehmen_jetzt(), stam.schluessel(haendler)))
        if z["artikelnummer"]
    }
    con.close()

    vorgaenge = []
    for index, zeile in enumerate(zeilen):
        preis = parse_decimal(zeile.get(sp_preis), 0.0)
        nummer = str(zeile.get(sp_nr) or "").strip() if sp_nr else ""
        name = str(zeile.get(sp_name) or "").strip() if sp_name else ""
        gebinde = str(zeile.get(sp_inhalt) or "").strip() if sp_inhalt else ""
        if preis <= 0 or not (name or nummer):
            continue
        menge, einheit = gebinde_aus_text(gebinde or name)
        vorgang = {
            "nr": index, "artikelnummer": nummer, "name": name or f"Artikel {nummer}",
            "gebinde": gebinde, "menge": menge, "einheit": einheit, "preis": preis,
            "art": "neu", "product_id": None, "treffer": "", "kandidaten": [],
        }
        pid = haendler_nummern.get(nummer) if nummer else None
        if not pid and nummer and ist_hausnummer(nummer):
            treffer = nach_haus.get(nummer.upper())
            pid = treffer["id"] if treffer else None
        if pid:
            produkt = next((p for p in produkte if p["id"] == pid), None)
            vorgang.update(art="preis", product_id=pid, treffer=produkt["name"] if produkt else "")
        else:
            gleich = nach_name.get(namens_schluessel(name)) if name else None
            if gleich:
                vorgang.update(art="verknuepfen", product_id=gleich["id"], treffer=gleich["name"])
            else:
                bewertet = sorted(
                    ((aehnlichkeit(name, p["name"]), p) for p in produkte), key=lambda x: x[0], reverse=True
                )[:AEHNLICH_VORSCHLAEGE]
                kandidaten = [{"id": p["id"], "name": p["name"], "gebinde": p["package_size"],
                               "wert": round(w, 2)} for w, p in bewertet if w >= AEHNLICH_AB]
                if kandidaten:
                    vorgang.update(art="frage", kandidaten=kandidaten)
        vorgaenge.append(vorgang)
    return vorgaenge


def import_speichern(daten):
    token = uuid.uuid4().hex[:12]
    os.makedirs(IMPORT_DIR, exist_ok=True)
    with open(os.path.join(IMPORT_DIR, f"{token}.json"), "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False)
    # alte Zwischenstände aufräumen
    grenze = datetime.now().timestamp() - 24 * 3600
    for datei in os.listdir(IMPORT_DIR):
        pfad = os.path.join(IMPORT_DIR, datei)
        if os.path.isfile(pfad) and os.path.getmtime(pfad) < grenze:
            try:
                os.remove(pfad)
            except OSError:
                pass
    return token


def import_laden(token):
    pfad = os.path.join(IMPORT_DIR, f"{os.path.basename(str(token or ''))}.json")
    if not os.path.exists(pfad):
        return None
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


# =====================================================================
#   VERWALTUNG NEU (November 2026) – gemeinsame Hilfsfunktionen
# =====================================================================

WOCHENTAGE_KURZ = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]


def smtp_is_configured():
    return all(os.environ.get(key) for key in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def email_sieht_gueltig_aus(address):
    address = str(address or "").strip()
    if not address or " " in address or address.count("@") != 1:
        return False
    domain = address.split("@", 1)[1]
    return "." in domain and not domain.startswith(".") and not domain.endswith(".")


def freundliches_datum(value, mit_zeit=True):
    """'heute, 12:15' · 'gestern, 09:02' · 'Mo 16.11., 08:30' · '03.10.2025'"""
    text = str(value or "").strip()
    moment = parse_order_created_at(text)
    if moment == datetime.min:
        return text
    heute = berlin_now().date()
    tag = moment.date()
    zeit = moment.strftime("%H:%M") if (mit_zeit and (moment.hour or moment.minute)) else ""
    if tag == heute:
        datum = "heute"
    elif tag == heute - timedelta(days=1):
        datum = "gestern"
    elif abs((heute - tag).days) < 7:
        datum = f"{WOCHENTAGE_KURZ[tag.weekday()]} {tag.strftime('%d.%m.')}"
    elif tag.year == heute.year:
        datum = tag.strftime("%d.%m.")
    else:
        datum = tag.strftime("%d.%m.%Y")
    return f"{datum}, {zeit}" if zeit else datum


def stunden_text(minutes, mit_vorzeichen=False):
    """Einheitliche Stundenanzeige: 82:30 Std. bzw. +2:30 / −7:30"""
    minutes = int(round(minutes or 0))
    vorzeichen = ""
    if mit_vorzeichen:
        vorzeichen = "+" if minutes > 0 else ("−" if minutes < 0 else "±")
    minutes = abs(minutes)
    return f"{vorzeichen}{minutes // 60}:{minutes % 60:02d} Std."


def offene_bestellungen():
    return [order for order in get_orders() if not order["completed_at"]]


def bestell_positionen(order_ids, nur_offene=True):
    """Alle Positionen der angegebenen Bestellungen in einem Rutsch."""
    order_ids = [int(order_id) for order_id in order_ids if str(order_id).isdigit()]
    if not order_ids:
        return []
    placeholders = ",".join("?" for _ in order_ids)
    con = db()
    query = (
        "SELECT oi.* FROM order_items oi JOIN orders o ON o.id = oi.order_id "
        f"WHERE o.unternehmen_id=? AND oi.deleted_at IS NULL AND oi.order_id IN ({placeholders})"
    )
    if nur_offene:
        query += " AND oi.completed_at IS NULL"
    rows = con.execute(query, [unternehmen_jetzt()] + order_ids).fetchall()
    con.close()
    return rows


def einkaufsliste_offen():
    """Offene Positionen aller Standorte, gruppiert nach Händler (Bezugsquelle)."""
    orders = offene_bestellungen()
    orders_by_id = {order["id"]: order for order in orders}
    haendler = {}
    for item in bestell_positionen(orders_by_id.keys()):
        order = orders_by_id.get(item["order_id"])
        if not order:
            continue
        source = (item["source"] or "").strip() or "Ohne Händler"
        key = (normalize_text_key(item["product_name"]), normalize_text_key(item["package_size"]))
        entry = haendler.setdefault(source, {}).setdefault(key, {
            "product_name": item["product_name"] or "",
            "package_size": item["package_size"] or "",
            "category": item["category"] or "",
            "total": 0,
            "by_location": {},
            "item_ids": [],
        })
        quantity = int(item["quantity"] or 0)
        entry["total"] += quantity
        location = order["location"] or "Ohne Standort"
        entry["by_location"][location] = entry["by_location"].get(location, 0) + quantity
        entry["item_ids"].append(str(item["id"]))
    return haendler


def bestellungen_automatisch_erledigen():
    """Eine Bestellung, deren Positionen alle abgehakt sind, gilt als erledigt."""
    con = db()
    rows = con.execute(
        """
        SELECT o.id FROM orders o
        WHERE o.unternehmen_id = ? AND o.completed_at IS NULL
          AND EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.id AND i.unternehmen_id = o.unternehmen_id AND i.deleted_at IS NULL)
          AND NOT EXISTS (SELECT 1 FROM order_items i WHERE i.order_id = o.id AND i.unternehmen_id = o.unternehmen_id AND i.deleted_at IS NULL AND i.completed_at IS NULL)
        """,
        (unternehmen_jetzt(),),
    ).fetchall()
    con.close()
    ids = [str(row["id"]) for row in rows]
    if ids:
        set_orders_completed(ids, completed=True)
    return len(ids)


def create_supplier_pdf(source, entries):
    """Einkaufsliste für einen Händler als A4-PDF."""
    number = berlin_now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4].upper()
    filename = f"einkauf_{slug_filename(source).rsplit('.', 1)[0][:30]}_{number}.pdf"
    path = os.path.join(ORDER_DIR, filename)
    doc = SimpleDocTemplate(path, pagesize=A4, rightMargin=14 * mm, leftMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    text = ParagraphStyle("EinkaufText", parent=styles["BodyText"], fontSize=8.6, leading=10.5, wordWrap="CJK")
    head = ParagraphStyle("EinkaufHead", parent=text, fontName="Helvetica-Bold")
    story = [
        Paragraph(f"Einkaufsliste: {esc(source)}", styles["Title"]),
        Paragraph(f"Erstellt am {berlin_now().strftime('%d.%m.%Y %H:%M')} · alle offenen Bestellungen", styles["Normal"]),
        Spacer(1, 6 * mm),
    ]
    rows = [pdf_table_row(["Produkt", "Gebinde", "Menge", "Aufteilung je Standort"], head)]
    for entry in sorted(entries, key=lambda e: (e["category"].lower(), e["product_name"].lower())):
        aufteilung = ", ".join(f"{loc}: {qty}" for loc, qty in sorted(entry["by_location"].items()))
        rows.append(pdf_table_row([entry["product_name"], entry["package_size"], str(entry["total"]), aufteilung], text))
    table = Table(rows, colWidths=[70 * mm, 38 * mm, 16 * mm, 58 * mm], repeatRows=1, splitByRow=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (2, 1), (2, -1), "RIGHT"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(table)
    doc.build(story)
    with open(path, "rb") as f:
        store_pdf_file(filename, f.read())
    return filename


def rename_category(old_name, new_name):
    """Benennt eine Warengruppe um – auch bei allen Produkten. Gibt die Zahl geänderter Produkte zurück."""
    old_key = normalize_text_key(old_name)
    con = db()
    changed = 0
    for row in con.execute("SELECT id, category FROM products WHERE deleted_at IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchall():
        categories = product_categories(row)
        if any(normalize_text_key(c) == old_key for c in categories):
            updated = []
            for category in categories:
                category = new_name if normalize_text_key(category) == old_key else category
                if normalize_text_key(category) not in {normalize_text_key(u) for u in updated}:
                    updated.append(category)
            con.execute("UPDATE products SET category=? WHERE id=? AND unternehmen_id=?", (category_text(updated), row["id"], unternehmen_jetzt()))
            changed += 1
    jetzt = berlin_now().isoformat(timespec="seconds")
    new_row = con.execute("SELECT id FROM categories WHERE name=? COLLATE NOCASE AND unternehmen_id=?", (new_name, unternehmen_jetzt())).fetchone()
    old_row = con.execute("SELECT id FROM categories WHERE name=? COLLATE NOCASE AND deleted_at IS NULL AND unternehmen_id=?", (old_name, unternehmen_jetzt())).fetchone()
    if new_row and (not old_row or new_row["id"] != old_row["id"]):
        con.execute("UPDATE categories SET active=1, deleted_at=NULL, category_key=? WHERE id=?", (category_key(new_name), new_row["id"]))
        if old_row:
            con.execute("UPDATE categories SET active=0, deleted_at=? WHERE id=?", (jetzt, old_row["id"]))
    elif old_row:
        con.execute("UPDATE categories SET name=?, category_key=? WHERE id=?", (new_name, category_key(new_name), old_row["id"]))
    con.commit()
    con.close()
    if not new_row and not old_row:
        ensure_category(new_name)
    return changed


GRUPPEN_TRENNZEICHEN = ",;|/\n"


def gruppenname_pruefen(name):
    name = str(name or "").strip()
    if not name:
        return "Bitte einen Namen eingeben."
    if any(zeichen in name for zeichen in GRUPPEN_TRENNZEICHEN):
        return "Bitte im Namen kein Komma, Semikolon, / oder | verwenden – sonst wird die Gruppe beim Speichern in zwei geteilt. Tipp: „&“ statt Komma."
    return ""


def admin_hinweise():
    """Dinge, um die sich der Admin kümmern sollte – erscheinen auf der Übersicht."""
    hinweise = []
    settings = load_settings()
    if not versand_bereit("tagesmail"):
        hinweise.append(("E-Mail-Versand ist auf dem Server nicht eingerichtet. Bestell-PDFs und der Monats-Export gehen dadurch nicht per Mail raus.", "/admin/settings", "Einstellungen"))
    for key, label in (("order_email_to", "Bestellungen"), ("time_export_email", "Zeiten-Export")):
        address = settings.get(key, "")
        if address and not email_sieht_gueltig_aus(address):
            hinweise.append((f"Die E-Mail-Adresse für {label} sieht unvollständig aus: {address}", "/admin/settings", "Korrigieren"))
    status = str(settings.get("last_auto_time_export_status") or "")
    if "fehl" in status.lower() or "error" in status.lower():
        hinweise.append((f"Der letzte automatische Zeiten-Export hat nicht geklappt: {status}", "/admin/time", "Ansehen"))
    if not push_is_configured():
        hinweise.append(("Push-Nachrichten bei neuen Bestellungen sind auf dem Server noch nicht eingerichtet.", "/admin/settings", "Mehr dazu"))
    rechnungen = len(cockpit_invoice_orders())
    if rechnungen:
        hinweise.append((f"{rechnungen} abgeholte Kundenaufträge warten auf eine Rechnung.", "/admin/orders?ansicht=rechnung", "Ansehen"))
    return hinweise

ERLEDIGT_MARKE = '<span class="vw-marke gruen">✓ erledigt</span>'


WOCHENTAGE_LANG = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def tag_titel(iso):
    """'Heute · Freitag, 20.11.' bzw. 'Mittwoch, 18.11.'"""
    try:
        tag = datetime.strptime(iso, "%Y-%m-%d").date()
    except ValueError:
        return iso
    text = f"{WOCHENTAGE_LANG[tag.weekday()]}, {tag.strftime('%d.%m.')}"
    heute = berlin_now().date()
    if tag == heute:
        return "Heute · " + text
    if tag == heute - timedelta(days=1):
        return "Gestern · " + text
    return text


def stunden_kurz(minutes, mit_vorzeichen=False):
    return stunden_text(minutes, mit_vorzeichen).replace(" Std.", "")



# ====================================================================== Inventur
# Admin startet eine Inventur (Stichtag + Standorte). Jeder Standort zählt sein Sortiment am Handy,
# jede Eingabe wird sofort gespeichert. Im Adminbereich entsteht daraus ein Inventurdokument je Standort.

def inventur_init():
    con = db()
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS inventuren (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titel TEXT NOT NULL,
            stichtag TEXT NOT NULL,
            standorte TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'offen',
            notiz TEXT NOT NULL DEFAULT '',
            erstellt TEXT NOT NULL,
            abgeschlossen TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS inventur_posten (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            inventur_id INTEGER NOT NULL,
            location_id TEXT NOT NULL,
            product_id INTEGER,
            name TEXT NOT NULL,
            gebinde TEXT NOT NULL DEFAULT '',
            kategorie TEXT NOT NULL DEFAULT '',
            menge REAL,
            einkaufspreis REAL,
            gezaehlt_von TEXT NOT NULL DEFAULT '',
            geaendert TEXT NOT NULL DEFAULT ''
        );
        CREATE UNIQUE INDEX IF NOT EXISTS inventur_posten_produkt ON inventur_posten(inventur_id, location_id, product_id) WHERE product_id IS NOT NULL;
        CREATE TABLE IF NOT EXISTS inventur_meldungen (
            inventur_id INTEGER NOT NULL,
            location_id TEXT NOT NULL,
            von TEXT NOT NULL DEFAULT '',
            zeit TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (inventur_id, location_id)
        );
        """
    )
    add_column_if_missing(con, "inventur_posten", "preis_manuell", "INTEGER DEFAULT 0")
    con.commit()
    con.close()


def inventur_jetzt():
    return berlin_now().strftime("%Y-%m-%d %H:%M")


def inventur_zahl(text):
    """'2,5' / '2.5' / '' -> 2.5 / None"""
    t = (text or "").strip().replace(" ", "")
    if not t:
        return None
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        wert = float(t)
    except ValueError:
        return None
    if wert < 0 or wert > 100000:
        return None
    return round(wert, 3)


def inventur_menge_text(wert):
    if wert is None:
        return ""
    text = f"{float(wert):.3f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def inventur_euro(wert):
    if wert is None:
        return "–"
    return f"{wert:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def inventur_holen(inventur_id):
    con = db()
    zeile = con.execute("SELECT * FROM inventuren WHERE id=? AND unternehmen_id=?", (inventur_id, unternehmen_jetzt())).fetchone()
    con.close()
    return zeile


def inventur_standort_ids(inventur):
    return [s for s in (inventur["standorte"] or "").split(",") if s]


def inventur_offen_fuer(location_id):
    """Neueste offene Inventur, an der dieser Standort teilnimmt."""
    con = db()
    zeilen = con.execute("SELECT * FROM inventuren WHERE status='offen' AND unternehmen_id=? ORDER BY stichtag DESC, id DESC", (unternehmen_jetzt(),)).fetchall()
    con.close()
    for z in zeilen:
        if location_id in inventur_standort_ids(z):
            return z
    return None


def inventur_produkte(location_id):
    """Was der Standort zählt: sein aktives Sortiment."""
    return get_products(True, buyer_key=location_id, sort="category")


def inventur_posten(inventur_id, location_id=None):
    """Solange die Inventur laeuft, gilt der aktuelle Einkaufspreis aus dem Sortiment.
    Ein hier von Hand eingetragener Preis gewinnt immer.
    Erst beim Abschliessen wird der Preis in den Posten festgeschrieben."""
    con = db()
    uid = unternehmen_jetzt()
    status = con.execute("SELECT status, COALESCE(eingefroren_am, '') AS eingefroren_am FROM inventuren WHERE id=? AND unternehmen_id=?", (inventur_id, uid)).fetchone()
    offen = not (status and status["status"] == "abgeschlossen")
    preis = ("CASE WHEN ip.preis_manuell=1 THEN ip.einkaufspreis ELSE p.einkaufspreis END"
             if offen else "ip.einkaufspreis")
    # AP09: bei festgeschriebenen Inventuren gilt ausschließlich, was beim Abschluss gespeichert wurde
    rumpf = (f"SELECT ip.id, ip.inventur_id, ip.location_id, ip.product_id, ip.name, ip.gebinde, ip.kategorie, "
             f"ip.menge, {preis} AS einkaufspreis, ip.preis_manuell, ip.gezaehlt_von, ip.geaendert, "
             f"ip.preis_quelle, ip.preis_stand, ip.inhalt_menge, ip.inhalt_einheit, ip.gebinde_ganz, ip.lose_menge, ip.wert, ip.bewertung_hinweis, "
             f"p.inhalt_menge AS produkt_inhalt, p.inhalt_einheit AS produkt_einheit "
             f"FROM inventur_posten ip LEFT JOIN products p ON p.id = ip.product_id AND p.unternehmen_id = ip.unternehmen_id "
             f"WHERE ip.inventur_id=? AND ip.unternehmen_id=?")
    if location_id:
        zeilen = con.execute(rumpf + " AND ip.location_id=? ORDER BY ip.kategorie COLLATE NOCASE, ip.name COLLATE NOCASE",
                             (inventur_id, uid, location_id)).fetchall()
    else:
        zeilen = con.execute(rumpf + " ORDER BY ip.location_id, ip.kategorie COLLATE NOCASE, ip.name COLLATE NOCASE",
                             (inventur_id, uid)).fetchall()
    con.close()
    return zeilen


def inventur_menge_speichern(inventur_id, location_id, product_id, menge, von, ganz=None, lose=None):
    """Speichert eine gezählte Menge (None = Feld geleert -> wieder 'nicht gezählt').

    AP09: ``ganz`` und ``lose`` halten fest, wie gezählt wurde (ganze Gebinde und lose Menge); ``menge`` bleibt die Menge in Gebinden.
    Eine festgeschriebene (abgeschlossene) Inventur lässt sich nicht mehr ändern – dann ``False``."""
    con = db()
    uid = unternehmen_jetzt()
    try:
        produkt = con.execute("SELECT * FROM products WHERE id=? AND unternehmen_id=?", (product_id, uid)).fetchone()
        if not produkt:
            return False
        alt = con.execute("SELECT id FROM inventur_posten WHERE inventur_id=? AND location_id=? AND product_id=? AND unternehmen_id=?",
                          (inventur_id, location_id, product_id, uid)).fetchone()
        if menge is None:
            if alt:
                con.execute("DELETE FROM inventur_posten WHERE id=? AND unternehmen_id=?", (alt["id"], uid))
        else:
            ek = produkt["einkaufspreis"] if "einkaufspreis" in produkt.keys() else None
            kategorie = (product_categories(produkt) or ["Allgemein"])[0]
            inh_m = produkt["inhalt_menge"] if "inhalt_menge" in produkt.keys() else None
            inh_e = produkt["inhalt_einheit"] if "inhalt_einheit" in produkt.keys() else None
            if alt:
                # ein von Hand festgelegter Preis bleibt beim Neuzählen erhalten; Gebindegröße und -einheit zum Zählzeitpunkt werden festgehalten
                con.execute("UPDATE inventur_posten SET menge=?, einkaufspreis=CASE WHEN preis_manuell=1 THEN einkaufspreis ELSE ? END, name=?, gebinde=?, kategorie=?, "
                            "gezaehlt_von=?, geaendert=?, gebinde_ganz=?, lose_menge=?, inhalt_menge=?, inhalt_einheit=? WHERE id=? AND unternehmen_id=?",
                            (menge, ek, produkt["name"], produkt["package_size"] or "", kategorie, (von or "")[:60], inventur_jetzt(), ganz, lose, inh_m, inh_e, alt["id"], uid))
            else:
                con.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis, gezaehlt_von, geaendert, "
                            "gebinde_ganz, lose_menge, inhalt_menge, inhalt_einheit, unternehmen_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (inventur_id, location_id, product_id, produkt["name"], produkt["package_size"] or "", kategorie, menge, ek, (von or "")[:60],
                             inventur_jetzt(), ganz, lose, inh_m, inh_e, uid))
        con.commit()
        return True
    except sqlite3.IntegrityError:
        con.rollback()
        return False
    finally:
        con.close()


def inventur_zusammenfassung(inventur):
    """-> {location_id: {posten, gezaehlt, sortiment, wert, ohne_preis, meldung}}"""
    con = db()
    meldungen = {m["location_id"]: m for m in con.execute("SELECT * FROM inventur_meldungen WHERE inventur_id=? AND unternehmen_id=?", (inventur["id"], unternehmen_jetzt())).fetchall()}
    con.close()
    alle_posten = inventur_posten(inventur["id"])
    ergebnis = {}
    for lid in inventur_standort_ids(inventur):
        posten = [p for p in alle_posten if p["location_id"] == lid]
        mit_menge = [p for p in posten if (p["menge"] or 0) > 0]
        wert = sum((p["menge"] or 0) * (p["einkaufspreis"] or 0) for p in mit_menge)
        ergebnis[lid] = {
            "posten": posten,
            "gezaehlt": len([p for p in posten if p["product_id"] is not None]),
            "sortiment": len(inventur_produkte(lid)),
            "wert": wert,
            "ohne_preis": [p for p in mit_menge if p["einkaufspreis"] is None],
            "meldung": meldungen.get(lid),
        }
    return ergebnis


# AP02: Adresse -> (Funktion im Modul, nötiges Recht, Seitentitel)
AP02_SEITEN = {
    "/admin/sicherung": ("seite_sicherung", "sicherung.verwalten", "Datensicherung"),
    "/admin/benutzer": ("seite_benutzer", "benutzer.verwalten", "Benutzer"),
    "/admin/zwei-faktor": ("seite_zwei_faktor", "", "Zweiter Schritt"),
    "/admin/geraete": ("seite_geraete", "geraete.verwalten", "Geräte"),
    "/admin/sitzungen": ("seite_sitzungen", "", "Sitzungen"),
    "/admin/unternehmen": ("seite_unternehmen", "", "Unternehmen"),
    "/admin/protokoll": ("seite_protokoll", "", "Änderungsprotokoll"),
}
# AP04: Artikel, Lieferanten und Prüfliste (eigene Datei verwaltung_stammdaten.py)
AP04_RECHT = "sortiment.verwalten"
# AP05 (RECHTEPRUEFUNG R2/R3): Bestellseiten brauchen "bestellungen.verwalten", die alten Sortimentsformulare "sortiment.verwalten".
BESTELL_VORSILBEN = ("/admin/orders", "/admin/einkauf", "/admin/bestellungen", "/admin/order-items")
SORTIMENT_PFADE = (
    "/admin/products", "/admin/edit-product", "/admin/categories", "/admin/import", "/admin/import-template.csv",
    "/admin/add-product", "/admin/update-product", "/admin/delete-product", "/admin/bulk-products",
    "/admin/add-category", "/admin/rename-category", "/admin/delete-category", "/admin/import-confirm",
    "/admin/import-products",
)
PREIS_SEITEN = ("/admin/preisliste", "/admin/preisliste/vorschau", "/admin/kalkulation/preise")
AP04_VORSILBEN = ("/admin/artikel/", "/admin/lieferanten/", "/admin/stammdaten/")
AP02_VORSILBEN = ("/admin/sicherung/", "/admin/benutzer/", "/admin/zwei-faktor/",
                  "/admin/geraete/", "/admin/sitzungen/", "/admin/unternehmen/")

# AP02 Nachbesserung: was der Notfallzugang sehen darf. Alles andere ist für
# ihn gesperrt, damit er die Rollen und die Zwei-Faktor-Anmeldung nicht
# umgehen kann.
NOTZUGANG_ERLAUBT = (
    "/admin/benutzer", "/admin/sicherung", "/admin/sitzungen",
    "/admin/geraete", "/admin/protokoll", "/admin/logout",
    "/static/", "/manifest.json",
)


class App(BaseHTTPRequestHandler):
    # ---------------- Sitzungen (AP02) ----------------
    # Die Namen is_admin() und current_buyer_key() bleiben, damit die
    # vorhandenen Seiten unverändert weiterlaufen. Dahinter liegt jetzt eine
    # echte Sitzung in der Datenbank statt eines festen Cookie-Werts.

    def cookie_wert(self, name):
        c = cookies.SimpleCookie(self.headers.get("Cookie"))
        morsel = c.get(name)
        return morsel.value if morsel else ""

    def sitzung(self, art=None):
        """Die gültige Sitzung zu dieser Anfrage, oder None.

        Wird je Anfrage einmal geholt und dann gemerkt – eine Seite fragt
        mehrfach danach.
        """
        if not hasattr(self, "_op_sitzungen"):
            self._op_sitzungen = {}
        for cookie_name, sitzungs_art in (("admin", "admin"), ("buyer", "standort")):
            if art and sitzungs_art != art:
                continue
            if cookie_name in self._op_sitzungen:
                eintrag = self._op_sitzungen[cookie_name]
            else:
                eintrag = sich.sitzung(self.cookie_wert(cookie_name))
                self._op_sitzungen[cookie_name] = eintrag
            if eintrag and eintrag.get("art") == sitzungs_art:
                return eintrag
        return None

    def sitzungs_id(self):
        eintrag = self.sitzung()
        return eintrag["id"] if eintrag else ""

    def is_admin(self):
        return bool(self.sitzung(art="admin"))

    def current_buyer_key(self):
        eintrag = self.sitzung(art="standort")
        if not eintrag:
            return None
        schluessel = eintrag.get("standort") or ""
        # Der Standort kann zwischenzeitlich gelöscht worden sein.
        return schluessel if find_location(schluessel) else None

    def angemeldeter_benutzer(self):
        eintrag = self.sitzung(art="admin")
        if not eintrag or not eintrag.get("benutzer_id"):
            return None
        person_ = sich.benutzer(eintrag["benutzer_id"])
        # AP13: ein abgeschaltetes Konto hat sofort keine Rechte mehr – auch wenn eine alte Sitzung noch existiert
        if not person_ or not person_.get("aktiv", 1):
            return None
        return person_

    def ist_notzugang(self):
        """Angemeldet über den Notfallzugang, nicht über ein Konto."""
        eintrag = self.sitzung(art="admin")
        return bool(eintrag) and not eintrag.get("benutzer_id")

    def aktuelle_rechte(self):
        """Die Rechte der angemeldeten Person im geltenden Unternehmen.

        AP02 Nachbesserung: der Notfallzugang bekommt **nicht** alle Rechte.
        Er darf nur, was zum Aufräumen nötig ist – Konten verwalten und
        Datensicherung. Sonst ließe sich über ihn die Zwei-Faktor-Anmeldung
        und das Rollensystem umgehen.
        """
        # AP13: je Anfrage einmal berechnen (Navigation und Seitenprüfung fragen mehrfach)
        zw_ = getattr(self, "_op_rechte_zw", None)
        if zw_ is not None:
            return set(zw_)
        erg_ = self._aktuelle_rechte_berechnen()
        self._op_rechte_zw = frozenset(erg_)
        return set(erg_)

    def _aktuelle_rechte_berechnen(self):
        person = self.angemeldeter_benutzer()
        if person:
            uid_ = self.aktuelles_unternehmen()
            rechte_ = set(sich.rechte_von(person, uid_))
            eintrag_ = sich.rolle_von(person, uid_)
            # AP13: Standortzuordnung des Kontos als Markierungen (standort:beschraenkt, standort:<id>)
            rechte_ |= zugs.markierungen(person["id"], uid_, eintrag_["rolle"] if eintrag_ else "")
            return rechte_
        if self.is_admin():
            return set(NOTZUGANG_RECHTE)
        return set()

    def notzugang_gesperrt(self, path):
        """Darf der Notfallzugang diese Adresse sehen?

        Eine zentrale Stelle für alle Adressen – sonst müssten 169 Seiten
        einzeln geprüft werden und eine vergessene wäre ein offenes Tor.
        """
        if not self.ist_notzugang():
            return False
        return not path.startswith(NOTZUGANG_ERLAUBT)

    def notzugang_abweisen(self):
        return self.send_html(page(
            "Notfallzugang",
            "<div class='error box narrow'>"
            "<h2>Dieser Bereich ist über den Notfallzugang gesperrt</h2>"
            "<p>Der Notfallzugang ist nur dafür da, Konten wieder in Ordnung "
            "zu bringen und an die Datensicherung zu kommen. Geschäftsdaten "
            "sind darüber nicht erreichbar.</p>"
            "<p>Bitte mit dem persönlichen Konto anmelden.</p>"
            "<p><a class=\"button\" href=\"/admin/benutzer\">Konten verwalten</a> "
            "<a class=\"button\" href=\"/admin/logout\">Abmelden</a></p></div>",
            admin=True), 403)

    def erneut_bestaetigt(self, form):
        """Erneute Eingabe des eigenen Passworts bei sensiblen Vorgängen.

        Verlangt für: Passwörter setzen, Konten abschalten, Geräte entfernen,
        Unternehmen anlegen, Sicherungen herunterladen.
        """
        eingabe = self.form_value(form, "bestaetigung")
        if not eingabe:
            return False, "Bitte zur Bestätigung das eigene Passwort eingeben."
        person = self.angemeldeter_benutzer()
        if person:
            richtig, _ = sich.pruefen(eingabe, person["passwort"])
            return (True, "") if richtig else (False, "Das Passwort stimmt nicht.")
        # Notfallzugang: die eingerichtete PIN gilt als Bestätigung
        if verify_pin(eingabe, load_settings().get("admin_pin_hash")):
            return True, ""
        return False, "Die PIN stimmt nicht."

    def darf(self, recht):
        return recht in self.aktuelle_rechte()

    def unternehmen_der_anfrage_setzen(self):
        """Merkt sich das Unternehmen dieser Anfrage für die Abfragen (AP03)."""
        try:
            _ANFRAGE.unternehmen_id = self.aktuelles_unternehmen()
        except Exception:
            _ANFRAGE.unternehmen_id = mand.STAMM_UNTERNEHMEN
        # Angaben für die Kopfleiste der Verwaltung (nur Anzeige)
        teil = urlparse(self.path)
        _ANFRAGE.pfad = teil.path
        _ANFRAGE.handler = self
        _ANFRAGE.zaehler = None
        wunsch = (parse_qs(teil.query).get("standort", [""])[0] or "").strip()
        _ANFRAGE.standort_filter = wunsch if wunsch and find_location(wunsch) else ""
        # AP13: Standortfilter für eingeschränkte Konten – gilt für alle lesenden Abfragen dieser Anfrage (siehe zugriffsstandorte)
        zugs.kontext_loeschen()
        try:
            if teil.path.startswith(("/admin", "/standort", "/api")):
                zugs.kontext_setzen(self.aktuelle_rechte())
        except Exception:
            zugs.kontext_setzen({"standort:beschraenkt"})      # im Zweifel nichts zeigen
        _ANFRAGE.person_name = _ANFRAGE.person_rolle = ""
        try:
            person = self.angemeldeter_benutzer()
            if person:
                _ANFRAGE.person_name = person.get("name") or person.get("email") or ""
                if person.get("rollen"):
                    _ANFRAGE.person_rolle = str(person["rollen"][0].get("rolle", "")).replace("_", " ").capitalize()
            elif self.is_admin():
                _ANFRAGE.person_name = "Verwaltung"
                _ANFRAGE.person_rolle = "gemeinsamer Zugang"
        except Exception:
            pass

    def aktuelles_unternehmen(self):
        """Welches Unternehmen gilt – allein aus der Sitzung (AP02-7).

        Eine Kennung aus der Adresszeile oder einem Formular wird nie
        übernommen.
        """
        eintrag = self.sitzung()
        kennung = mand.aus_sitzung(eintrag) if eintrag else None
        return kennung or mand.STAMM_UNTERNEHMEN

    def sicher(self):
        """Läuft die Anfrage über HTTPS? Mit konfigurierter Adresse gilt deren Schema."""
        if OEFFENTLICHE_ADRESSE:
            return OEFFENTLICHE_ADRESSE.startswith("https://")
        weiter = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        if weiter:
            return weiter == "https"
        gastgeber = (self.headers.get("Host") or "").split(":")[0]
        return gastgeber not in ("localhost", "127.0.0.1", "::1")

    def setze_sitzungs_cookie(self, name, wert, loeschen=False):
        """Setzt ein Sitzungs-Cookie mit allen Schutzmerkmalen.

        ``Secure`` fehlte vorher (Befund S7). Es wird nur gesetzt, wenn die
        Anfrage über HTTPS kam – sonst käme das Cookie im Testbetrieb auf
        localhost nie an.
        """
        teile = [f"{name}={'' if loeschen else wert}", "HttpOnly", "SameSite=Lax", "Path=/"]
        if loeschen:
            teile.append("Max-Age=0")
        if self.sicher():
            teile.append("Secure")
        self.send_header("Set-Cookie", "; ".join(teile))

    def base_url(self):
        host = self.headers.get("Host") or f"localhost:{PORT}"
        return f"http://{host}"

    def send_html(self, html_bytes, status=200):
        # AP02: jedes POST-Formular bekommt beim Ausliefern das
        # Sicherheitsmerkmal gegen fremde Absender (Befund S6). So sind alle
        # vorhandenen Formulare geschützt, ohne 130 Seiten einzeln zu ändern.
        try:
            text = html_bytes.decode("utf-8")
            if "<form" in text:
                html_bytes = sich.formulare_stempeln(
                    text, self.sitzungs_id()
                ).encode("utf-8")
        except UnicodeDecodeError:
            pass
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        self.wfile.write(html_bytes)

    def send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        # Befund S10: die offene CORS-Freigabe gab es auf allen JSON-Antworten.
        # Sie gilt jetzt nur noch für die eine Schnittstelle, die von einer
        # fremden Seite aufgerufen wird (und die sich per Token selbst schützt).
        if urlparse(getattr(self, "path", "") or "").path == "/api/production-job":
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-API-Key")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def redirect(self, path):
        self.send_response(303)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.send_header("Location", path)
        self.end_headers()

    def read_form(self):
        # Die CSRF-Prüfung in do_POST liest den Rumpf schon. Ein zweites Lesen
        # würde ins Leere greifen, deshalb wird das Ergebnis gemerkt.
        gemerkt = getattr(self, "_op_form_puffer", None)
        if gemerkt is not None:
            self._op_form_puffer = None
            return gemerkt
        content_type = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_FORM_BYTES:
            raise RequestTooLarge("Die hochgeladenen Daten sind zu groß.")
        body = self.rfile.read(length)

        if content_type.startswith("multipart/form-data"):
            msg = BytesParser(policy=email_policy).parsebytes(
                b"Content-Type: " + content_type.encode("utf-8") + b"\r\n"
                b"MIME-Version: 1.0\r\n\r\n" + body
            )
            data = Formular()
            data.alle = {}
            for part in msg.iter_parts():
                disposition = part.get("Content-Disposition", "")
                if "form-data" not in disposition:
                    continue
                name = part.get_param("name", header="Content-Disposition")
                filename = part.get_param("filename", header="Content-Disposition")
                payload = part.get_payload(decode=True) or b""
                if not name:
                    continue
                if filename:
                    data[name] = UploadedFile(filename, payload)
                    data.alle.setdefault(name, []).append(data[name])
                else:
                    charset = part.get_content_charset() or "utf-8"
                    data[name] = payload.decode(charset, errors="replace")
                    data.alle.setdefault(name, []).append(data[name])
            return data

        raw = body.decode("utf-8", errors="replace")
        geparst = parse_qs(raw, keep_blank_values=True)
        data = Formular({k: v[0] if v else "" for k, v in geparst.items()})
        data.alle = geparst
        return data

    def read_json_payload(self, max_bytes=MAX_CART_DRAFT_BYTES):
        length = int(self.headers.get("Content-Length", 0))
        if length > max_bytes:
            raise RequestTooLarge("Die gespeicherten Warenkorbdaten sind zu groß.")
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {}
        return payload if isinstance(payload, dict) else {}

    def form_value(self, form, key, default=""):
        item = form.get(key, default)
        if isinstance(item, UploadedFile):
            return default
        return item if item is not None else default

    def do_OPTIONS(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/production-job":
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-API-Key")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.end_headers()
            return
        self.send_error(404)

    def show_cart_draft(self):
        buyer_key = self.current_buyer_key()
        location = find_location(buyer_key)
        if not buyer_key or not location_can_order(location):
            return self.send_json({"ok": False, "error": "Nicht angemeldet."}, 401)
        state, updated_at, revision = get_cart_draft(buyer_key)
        return self.send_json({"ok": True, "state": state, "updated_at": updated_at, "revision": revision})

    def handle_cart_draft(self):
        buyer_key = self.current_buyer_key()
        location = find_location(buyer_key)
        if not buyer_key or not location_can_order(location):
            return self.send_json({"ok": False, "error": "Nicht angemeldet."}, 401)
        payload = self.read_json_payload()
        if payload.get("action") == "clear":
            delete_cart_draft(buyer_key)
            return self.send_json({"ok": True, "cleared": True})
        if isinstance(payload.get("delta"), dict):
            # Neuer Weg: nur die Änderungen dieses Geräts (siehe merge_cart_draft)
            neu = merge_cart_draft(buyer_key, payload["delta"], payload.get("details") if isinstance(payload.get("details"), dict) else None)
            return self.send_json({"ok": True, "state": neu})
        state = sanitize_cart_state(payload.get("state") if isinstance(payload.get("state"), dict) else payload)
        save_cart_draft(buyer_key, state)
        return self.send_json({"ok": True})

    def current_push_owner(self):
        person = self.angemeldeter_benutzer()
        return person["email"] if person else ""

    def show_push_config(self):
        """Alte Adresse /push/config – gibt nur noch den öffentlichen Schlüssel und den Stand zurück (für den vorhandenen Schalter)."""
        if not self.is_admin():
            return self.send_json({"ok": False, "error": "Nicht angemeldet."}, 401)
        k = push_konfig()
        return self.send_json({"ok": True, "enabled": bool(k.get("simulation") or k.get("konfiguriert")) and bool(k.get("oeffentlich")), "publicKey": k.get("oeffentlich", "")})

    def handle_push_subscribe(self):
        """Alte Adresse: ordnet das Gerät jetzt dem angemeldeten Konto zu (keine Anmeldung für alle mehr)."""
        if not self.is_admin():
            return self.send_json({"ok": False, "error": "Nicht angemeldet."}, 401)
        payload = self.read_json_payload(max_bytes=MAX_PUSH_SUBSCRIPTION_BYTES)
        daten, status = vap12.api_geraet(self, payload)
        return self.send_json(daten, status)

    def handle_push_unsubscribe(self):
        if not self.is_admin():
            return self.send_json({"ok": False, "error": "Nicht angemeldet."}, 401)
        payload = self.read_json_payload(max_bytes=MAX_PUSH_SUBSCRIPTION_BYTES)
        daten, status = vap12.api_geraet_entfernen(self, payload)
        return self.send_json(daten, status)

    def handle_admin_push_test(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        return self.redirect("/admin/benachrichtigungen/einstellungen")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        self.unternehmen_der_anfrage_setzen()
        maybe_run_auto_time_export()
        if path.startswith("/admin") and self.notzugang_gesperrt(path):
            return self.notzugang_abweisen()
        if path.startswith("/admin") and self.ap09_rechte_fehlen(path):
            return self.send_html(page(
                "Kein Zugriff",
                "<div class='error box narrow'><p>Für diesen Bereich fehlt die Berechtigung.</p>"
                "<p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>",
                admin=True), 403)
        if path == "/gesundheit":
            # Für Überwachung (z. B. systemd-Wächter, nginx, externe Prüfung): nur ja/nein, keine Details.
            zustand = ress.gesundheit(db_pruefen=datenbank_lebt,
                                      faeden=["bestellabgleich", "sicherung", "systemwaechter"])
            return self.send_json({"ok": zustand["ok"]}, 200 if zustand["ok"] else 503)
        if path == "/manifest.json":
            return self.serve_manifest()
        if path == "/service-worker.js":
            return self.serve_file(os.path.join(STATIC_DIR, "service-worker.js"), "application/javascript", STATIC_DIR)
        if path.startswith("/static/"):
            return self.serve_file(os.path.join(STATIC_DIR, path[len("/static/"):]), None, STATIC_DIR)
        if path == "/cart-draft":
            return self.show_cart_draft()
        if path == "/shop" or path.startswith("/shop/"):
            ergebnis = sho.seite(self, path, parse_qs(parsed.query))
            if ergebnis:
                return sho.seite_senden(self, ergebnis[0], ergebnis[1])
        if path.startswith("/shop-bild/"):
            return sho.bild_senden(self, os.path.basename(path))
        if path.startswith("/api/shop/"):
            return sho.api_get(self, path, parse_qs(parsed.query))
        if path == "/push/config":
            return self.show_push_config()
        if path == "/admin/backup":
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.handle_backup()
        if path.startswith("/uploads/"):
            upload_name = os.path.basename(path.replace("/uploads/", "", 1))
            return self.serve_file(os.path.join(UPLOAD_DIR, upload_name), None, UPLOAD_DIR)
        if path.startswith("/order-images/"):
            if not self.is_admin():
                return self.redirect("/admin/login")
            image_name = os.path.basename(path.replace("/order-images/", "", 1))
            return self.serve_file(os.path.join(ORDER_IMAGE_DIR, image_name), None, ORDER_IMAGE_DIR)
        if path.startswith("/orders-download/"):
            if not (self.is_admin() or self.current_buyer_key()):
                return self.redirect("/login")
            pdf_name = os.path.basename(path.replace("/orders-download/", "", 1))
            pdf_data = read_order_pdf_data(pdf_name) if self.pdf_zugriff(pdf_name) else None
            if not pdf_data:
                self.send_error(404, "PDF wurde nicht gefunden.")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'attachment; filename="{pdf_name}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(pdf_data)
            return
        if path.startswith("/orders/"):
            # PDF darf vom Admin und vom eingeloggten Standort direkt geöffnet/gedruckt werden.
            if not (self.is_admin() or self.current_buyer_key()):
                return self.redirect("/login")
            pdf_name = os.path.basename(path.replace("/orders/", "", 1))
            pdf_data = read_order_pdf_data(pdf_name) if self.pdf_zugriff(pdf_name) else None
            if not pdf_data:
                self.send_error(404, "PDF wurde nicht gefunden.")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Disposition", f'inline; filename="{pdf_name}"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(pdf_data)
            return
        if path == "/":
            return self.show_order_form(query=parse_qs(parsed.query))
        if path == "/cockpit":
            return self.show_location_cockpit(query=parse_qs(parsed.query))
        if path == "/meine-bestellungen":
            return self.show_location_orders(query=parse_qs(parsed.query))
        if path == "/inventur":
            return self.show_inventur(query=parse_qs(parsed.query))
        if path == "/admin/inventur":
            return self.show_admin_inventur(query=parse_qs(parsed.query))
        if path == "/admin/inventur/ansicht":
            return self.show_admin_inventur_ansicht(query=parse_qs(parsed.query))
        if path == "/admin/inventur/zaehlen":
            return self.show_admin_inventur_zaehlen(query=parse_qs(parsed.query))
        if path == "/admin/inventur/pruefung":
            return self.show_admin_inventur_pruefung(query=parse_qs(parsed.query))
        if path == "/admin/inventur/export.csv":
            return self.show_admin_inventur_csv(query=parse_qs(parsed.query))
        if path == "/messages/select":
            return self.show_location_message_select(query=parse_qs(parsed.query))
        if path == "/messages":
            return self.show_location_messages(query=parse_qs(parsed.query))
        if path == "/choose":
            return self.show_buyer_choice()
        if path == "/time":      # AP11: die alte Handeingabe ohne PIN ist abgelöst
            return self.redirect("/standort/zeit")
        if path == "/standort/zeit":
            return self.ap11_standort_seite(parse_qs(parsed.query))
        if path == "/login":
            return self.show_buyer_login()
        if path == "/logout":
            sich.sitzung_widerrufen(self.cookie_wert("buyer"))
            self.send_response(303)
            self.setze_sitzungs_cookie("buyer", "", loeschen=True)
            self.send_header("Location", "/login")
            self.end_headers()
            return
        if path == "/admin/login":
            query = parse_qs(parsed.query)
            return self.show_admin_login(
                error=self.query_text(query, "error"), msg=self.query_text(query, "msg")
            )
        if path == "/admin/ersteinrichtung":
            if sich.benutzer_anzahl() > 0 or notzugang_eingerichtet():
                return self.redirect("/admin/login")
            return self.zeige_ersteinrichtung()
        # ---- AP02: Unternehmen, Benutzer, Geräte, Sitzungen, Sicherung ----
        if path in AP02_SEITEN:
            return self.zeige_ap02_seite(path, parse_qs(parsed.query))
        if path in vst.SEITEN:
            return self.zeige_ap04_seite(path, parse_qs(parsed.query))
        if path == "/admin/logout":
            # AP02: die Sitzung wird wirklich beendet, nicht nur das Cookie
            # gelöscht (Befund S3).
            sich.sitzung_widerrufen(self.cookie_wert("admin"))
            self.send_response(303)
            self.setze_sitzungs_cookie("admin", "", loeschen=True)
            self.send_header("Location", "/")
            self.end_headers()
            return
        if path == "/admin":
            return self.show_admin_overview(query=parse_qs(parsed.query))
        if path in zugs.DETAILSEITEN and self.is_admin() and not zugs.detail_erlaubt(self.aktuelle_rechte(), self.aktuelles_unternehmen(), path, parse_qs(parsed.query)):
            # AP13: Datensatzrecht – eingeschränkte Konten (Standortzuordnung) öffnen nur Datensätze ihrer Standorte; Antwort wie „nicht vorhanden"
            return self.send_html(page(
                "Nicht gefunden",
                "<div class='error box narrow'><p>Dieser Eintrag ist nicht vorhanden oder für Ihr Konto nicht freigegeben.</p>"
                "<p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>",
                admin=True), 404)
        if path.startswith("/admin/kundenbestellung") and self.is_admin() and not self.darf("kundenauftraege.verwalten"):
            return self.send_html(page(
                "Kein Zugriff",
                "<div class='error box narrow'><p>Für diesen Bereich fehlt die Berechtigung „Kundenaufträge verwalten“.</p>"
                "<p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>",
                admin=True), 403)
        if path == "/admin/kundenbestellungen":
            return self.show_kundenbestellungen(query=parse_qs(parsed.query))
        if path == "/admin/kundenbestellungen/kalender":
            return self.show_kundenbestellungen_kalender(query=parse_qs(parsed.query))
        if path == "/admin/kundenbestellungen/abgleich":
            return self.show_bestellabgleich(query=parse_qs(parsed.query))
        if path == "/admin/kundenbestellung":
            return self.show_kundenbestellung(query=parse_qs(parsed.query))
        if path == "/admin/kundenbestellung/druck":      # komplette Bestellung zum Ausdrucken (Recht oben geprüft)
            if not self.is_admin():
                return self.redirect("/admin/login")
            try:
                druck_id = int((parse_qs(parsed.query).get("id") or ["0"])[0])
            except ValueError:
                druck_id = 0
            druck = vau.druck_html(self, druck_id)
            if druck is None:
                return self.redirect("/admin/kundenbestellungen?error=" + quote_plus("Diesen Vorgang gibt es nicht."))
            return self.send_html(druck.encode("utf-8"))
        if path == "/admin/auftrag" and self.is_admin():      # früher eigene Seite, jetzt Teil der Auftragsakte (alte Links bleiben gültig)
            return self.redirect("/admin/kundenbestellung?id=" + quote_plus((parse_qs(parsed.query).get("id") or [""])[0]))
        if path == "/admin/offene-punkte" and self.is_admin():
            return self.redirect("/admin/kundenbestellungen#offen")
        if path == "/admin/mehr":
            return self.show_admin_more(query=parse_qs(parsed.query))
        if path == nav8.BEREICHSSEITE:
            return self.show_admin_bereich(query=parse_qs(parsed.query))
        if path == vmk.SEITE:       # Mailkonten: welches Konto wofür (Recht einstellungen.verwalten, zentral geprüft)
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page("Mailkonten", vmk.seite(self, parse_qs(parsed.query)), admin=True))
        if path == vsys.SEITE:      # AP13: Version / System (Recht einstellungen.verwalten, zentral geprüft)
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page("System", vsys.seite(self, parse_qs(parsed.query)), admin=True))
        if path in vap12.SEITEN or path in ("/api/suche", "/api/benachrichtigungen/zaehler", "/api/benachrichtigungen/konfig") or path == "/admin/benachrichtigungen/oeffnen":
            return self.ap12_get(path, parse_qs(parsed.query))      # AP12: Zentrale, Suche, Schnittstellen (nur mit Anmeldung; Inhalt nach Recht gefiltert)
        if path in vap11.SEITEN:      # AP11 (Rechte sind oben zentral geprüft)
            if not self.is_admin():
                return self.redirect("/admin/login")
            try:
                inhalt_ap11 = vap11.SEITEN[path](self, parse_qs(parsed.query))
            except Exception as fehler_ap11:      # eine kaputte Seite darf nie als leere Antwort enden
                print(f"[AP11] Fehler auf {path}: {fehler_ap11!r}", flush=True)
                import traceback as _tb
                _tb.print_exc()
                return self.send_html(page("Personal", '<section class="box"><h2>Diese Seite konnte nicht angezeigt werden</h2><p>Es ist ein Fehler aufgetreten. Es wurde nichts verändert. Bitte später noch einmal versuchen oder die Entwicklung informieren.</p></section>', admin=True), status=500)
            return self.send_html(page(vap11.TITEL.get(path, "Personal"), inhalt_ap11, admin=True))
        if path in vap11.DOWNLOADS:   # AP11: Personalexport – immer als Download, nur mit Recht
            if not self.is_admin():
                return self.redirect("/admin/login")
            try:
                daten, name, typ = vap11.download(self, path, parse_qs(parsed.query))
            except (per.Fehler, OSError):
                return self.redirect("/admin/personal/export?error=" + quote_plus("Die Datei ist nicht verfügbar."))
            return self.send_bytes(daten, typ, name, inline=False)
        if path in vap10.SEITEN:      # AP10 (Rechte und Unternehmen sind oben zentral geprüft)
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page(vap10.TITEL.get(path, "Buchhaltung"), vap10.SEITEN[path](self, parse_qs(parsed.query)), admin=True))
        if path in vap10.UMGELEITET_GET:
            return self.redirect(vap10.UMGELEITET_GET[path])
        if path in vap10.DOWNLOADS:   # AP10: Bankoriginal und Exportversionen – immer als Download
            if not self.is_admin():
                return self.redirect("/admin/login")
            try:
                daten, name, typ = vap10.download(self, path, parse_qs(parsed.query))
            except (bga.AbgleichFehler, OSError):
                return self.redirect("/admin/buchhaltung?error=" + quote_plus("Die Datei ist nicht verfügbar."))
            return self.send_bytes(daten, typ, name, inline=False)
        if path == "/admin/buchhaltung/status":
            return self.show_bh_status(query=parse_qs(parsed.query))
        if path in ("/admin/buchhaltung/quellen", "/admin/buchhaltung/einstellungen"):
            return self.show_bh_einstellungen(query=parse_qs(parsed.query))
        if path == "/admin/buchhaltung/uebersprungen/datei":
            return self.show_bh_uebersprungen_datei(query=parse_qs(parsed.query))
        if path == "/admin/buchhaltung/protokoll":
            return self.show_bh_protokoll(query=parse_qs(parsed.query))
        if path == "/admin/buchhaltung/vorschau":
            return self.show_bh_vorschau(query=parse_qs(parsed.query))
        if path == "/admin/buchhaltung/lieferanten":
            return self.show_bh_lieferanten(query=parse_qs(parsed.query))
        if path == "/admin/buchhaltung/belege":
            return self.show_bh_belege(query=parse_qs(parsed.query))
        if path == "/admin/buchhaltung/beleg":
            return self.show_bh_beleg(query=parse_qs(parsed.query))
        if path == "/admin/buchhaltung/datei":
            return self.show_bh_datei(query=parse_qs(parsed.query))
        if path == "/beleg":
            return self.show_beleg_foto(query=parse_qs(parsed.query))
        benoetigt = self.ap05_recht_fuer(path)
        if benoetigt and self.is_admin() and not self.darf(benoetigt):
            return self.send_html(page(
                "Kein Zugriff",
                "<div class='error box narrow'><p>Für diesen Bereich fehlt die Berechtigung "
                f"„{esc(dict(sich.RECHTE).get(benoetigt, benoetigt))}“.</p>"
                "<p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>",
                admin=True), 403)
        if path in vbw.PDF_SEITEN:
            return self.ap05_pdf(path, parse_qs(parsed.query))
        if path in vbw.SEITEN:
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page(vbw.TITEL.get(path, "Bestellungen"), vbw.SEITEN[path](self, parse_qs(parsed.query)), admin=True))
        if path == "/admin/auftrag/anhang":      # AP07: Anhang nur mit Recht, nur Auftragsbereich, immer als Download
            if not self.is_admin():
                return self.redirect("/admin/login")
            try:
                daten, name = vau.anhang_antwort(self, parse_qs(parsed.query))
            except (mab.Fehler, ValueError, OSError):
                return self.send_html(page("Kein Zugriff", "<div class='error box narrow'><p>Dieser Anhang ist nicht verfügbar.</p></div>", admin=True), 403)
            return self.send_bytes(daten, "application/octet-stream", name, inline=False)
        if path in vau.SEITEN:      # AP07
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page(vau.TITEL.get(path, "Aufträge"), vau.SEITEN[path](self, parse_qs(parsed.query)), admin=True))
        if path in vap.SEITEN:      # AP09
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page(vap.TITEL.get(path, "Rechnungen"), vap.SEITEN[path](self, parse_qs(parsed.query)), admin=True))
        if path in vap.DOKUMENTE:   # AP09: Originalrechnung, immer als Download
            if not self.is_admin():
                return self.redirect("/admin/login")
            try:
                daten, name = vap.dokument_antwort(self, parse_qs(parsed.query))
            except (rg.RgFehler, OSError):
                return self.redirect("/admin/rechnungen?error=" + quote_plus("Die Rechnung ist nicht verfügbar."))
            return self.send_bytes(daten, "application/octet-stream", name, inline=False)
        if path in vpr.SEITEN:      # AP08
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page(vpr.TITEL.get(path, "Produktion"), vpr.SEITEN[path](self, parse_qs(parsed.query)), admin=True))
        if path == "/standort/produktion":      # AP08: nur angemeldete Standorte, nur eigene Aufgaben
            return self.ap08_standort_seite(parse_qs(parsed.query))
        if path in ("/standort/auftraege", "/standort/auftrag"):      # AP07: nur angemeldete Standorte, nur eigene Aufträge
            return self.ap07_standort_seite(path, parse_qs(parsed.query))
        if path in vos.SEITEN:      # AP06
            if not self.is_admin():
                return self.redirect("/admin/login")
            return self.send_html(page(vos.TITEL.get(path, "Onlineshop"), vos.SEITEN[path](self, parse_qs(parsed.query)), admin=True))
        if path in PREIS_SEITEN and self.is_admin() and not self.darf("einkaufspreise.sehen"):
            return self.send_html(page(
                "Kein Zugriff",
                "<div class='error box narrow'><p>Einkaufspreise sind nur für Benutzer mit dem Recht "
                "„Einkaufspreise sehen“ sichtbar.</p><p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>",
                admin=True), 403)
        if path == "/admin/preisliste":
            return self.show_preisliste(query=parse_qs(parsed.query))
        if path == "/admin/preisliste/vorschau":
            return self.show_preisliste_vorschau(query=parse_qs(parsed.query))
        if path == "/admin/kalkulation":
            return self.show_kalkulation(query=parse_qs(parsed.query))
        if path == "/admin/kalkulation/rezept":
            return self.show_kalk_rezept(query=parse_qs(parsed.query))
        if path == "/admin/kalkulation/preise":
            return self.show_kalk_preise(query=parse_qs(parsed.query))
        if path == "/admin/rezepte":
            return self.show_rezepte(query=parse_qs(parsed.query))
        if path == "/admin/rezepte/blatt":
            return self.show_rezeptblatt(query=parse_qs(parsed.query))
        if path == "/admin/products":
            return self.show_products(query=parse_qs(parsed.query))
        if path == "/admin/edit-product":
            return self.show_edit_product(query=parse_qs(parsed.query))
        if path == "/admin/orders":
            return self.show_admin_orders(query=parse_qs(parsed.query))
        if path == "/admin/cockpit-content":
            return self.redirect("/admin/aufgaben")
        if path == "/admin/aufgaben":
            return self.show_aufgaben(query=parse_qs(parsed.query))
        if path == "/admin/messages":
            return self.show_admin_messages(query=parse_qs(parsed.query))
        if path == "/pdf-viewer":
            return self.show_pdf_viewer(query=parse_qs(parsed.query))
        if path in ALTE_PERSONALSEITEN:     # AP11: die alten Seiten (mit Klartext-Löhnen, überschreibbaren Zeiten) sind abgelöst – alte Lesezeichen führen zu den neuen Seiten
            return self.redirect(ALTE_PERSONALSEITEN[path])
        if path == "/admin/categories":
            return self.show_categories(query=parse_qs(parsed.query))
        if path == "/admin/import":
            return self.show_import(query=parse_qs(parsed.query))
        if path == "/admin/kalkulation/preise/vorlage.csv":
            return self.serve_preis_vorlage()
        if path == "/admin/buchhaltung/bank/vorlage.csv":
            return self.serve_auszug_vorlage()
        if path == "/admin/import-template.csv":
            return self.serve_import_template()
        if path == "/admin/settings":
            return self.show_settings(query=parse_qs(parsed.query))
        if path == "/admin/locations":
            return self.show_locations(query=parse_qs(parsed.query))
        if path == "/admin/visibility":
            ort = (parse_qs(parsed.query).get("location", [""])[0] or (get_locations()[0]["id"] if get_locations() else ""))
            return self.redirect("/admin/location?tab=sortiment&id=" + quote_plus(ort))
        if path == "/admin/location":
            return self.show_location_detail(query=parse_qs(parsed.query))
        self.send_html(page("Nicht gefunden", "<p>Diese Seite gibt es nicht.</p>", buyer_key=self.current_buyer_key()), 404)


    def serve_manifest(self):
        manifest = {
            "name": APP_NAME,
            "short_name": APP_SHORT_NAME,
            "description": "Internes Bestellsystem für Opa Peters.",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "orientation": "portrait",
            "background_color": BACKGROUND_COLOR,
            "theme_color": THEME_COLOR,
            "icons": [
                {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}
            ]
        }
        data = json.dumps(manifest, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/manifest+json; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def handle_backup(self):
        """Vollstaendige Sicherung als ZIP: Datenbank, Einstellungen, Bilder.

        Die Datenbank wird ueber die SQLite-Backup-Schnittstelle kopiert.
        Dadurch ist die Kopie auch dann in sich stimmig, wenn waehrend der
        Sicherung jemand bestellt oder Zeiten erfasst.
        """
        import tempfile
        import zipfile

        stempel = datetime.now().strftime("%Y-%m-%d_%H%M")
        ordner = tempfile.mkdtemp(prefix="sicherung-")
        kopie = os.path.join(ordner, "bestellsystem.db")
        try:
            quelle = sqlite3.connect(DB_PATH, timeout=30)
            ziel = sqlite3.connect(kopie)
            with ziel:
                quelle.backup(ziel)
            ziel.close()
            quelle.close()

            puffer = io.BytesIO()
            with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as paket:
                paket.write(kopie, "bestellsystem.db")
                if os.path.exists(SETTINGS_PATH):
                    paket.write(SETTINGS_PATH, "settings.json")
                bh_db = os.path.join(DATA_DIR, "buchhaltung", "buchhaltung.db")
                if os.path.exists(bh_db):
                    bh_kopie = kopie + ".bh"
                    quelle_bh = sqlite3.connect(bh_db)
                    ziel_bh = sqlite3.connect(bh_kopie)
                    quelle_bh.backup(ziel_bh)
                    ziel_bh.close()
                    quelle_bh.close()
                    paket.write(bh_kopie, "buchhaltung/buchhaltung.db")
                    os.remove(bh_kopie)
                bh_ordner = os.path.join(DATA_DIR, "buchhaltung")
                if os.path.isdir(bh_ordner):
                    for ordnerpfad, _unter, dateien in os.walk(bh_ordner):
                        if os.sep + "export" in ordnerpfad:
                            continue
                        for datei in dateien:
                            if datei.endswith(".db") or datei.endswith(".db-journal"):
                                continue
                            voll = os.path.join(ordnerpfad, datei)
                            paket.write(voll, os.path.join("buchhaltung", os.path.relpath(voll, bh_ordner)))
                for quellordner, name in ((UPLOAD_DIR, "uploads"), (ORDER_IMAGE_DIR, "order_images")):
                    if not os.path.isdir(quellordner):
                        continue
                    for datei in sorted(os.listdir(quellordner)):
                        voll = os.path.join(quellordner, datei)
                        if os.path.isfile(voll):
                            paket.write(voll, name + "/" + datei)
            daten = puffer.getvalue()
        except Exception as fehler:
            self.send_error(500, "Sicherung fehlgeschlagen: %s" % fehler)
            return
        finally:
            try:
                if os.path.exists(kopie):
                    os.remove(kopie)
                os.rmdir(ordner)
            except Exception:
                pass

        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", 'attachment; filename="sicherung_%s.zip"' % stempel)
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(daten)

    def serve_file(self, filepath, content_type, root):
        # Nur Dateien ausliefern, die wirklich im erlaubten Ordner liegen.
        # realpath löst ".." und Verknüpfungen auf, commonpath prüft die Lage.
        root_real = os.path.realpath(root)
        file_real = os.path.realpath(filepath)
        try:
            inside = os.path.commonpath([root_real, file_real]) == root_real
        except ValueError:
            inside = False
        if not inside or not os.path.isfile(file_real):
            self.send_error(404)
            return
        filepath = file_real
        if content_type is None:
            ext = os.path.splitext(filepath)[1].lower()
            content_type = {
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".png": "image/png",
                ".gif": "image/gif",
                ".webp": "image/webp",
                ".heic": "image/heic",
                ".heif": "image/heif",
                ".svg": "image/svg+xml",
                ".js": "application/javascript",
                ".json": "application/json",
                ".css": "text/css",
                ".woff2": "font/woff2",
                ".woff": "font/woff",
            }.get(ext, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        with open(filepath, "rb") as f:
            self.wfile.write(f.read())

    def sende_vorlage(self, dateiname, zeilen):
        inhalt = "\n".join(zeilen).encode("utf-8-sig")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f"attachment; filename={dateiname}")
        self.send_header("Content-Length", str(len(inhalt)))
        self.end_headers()
        self.wfile.write(inhalt)

    def serve_preis_vorlage(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        self.sende_vorlage("musterdatei_einkaufspreise.csv", [
            "Artikelnummer;Artikelbezeichnung;Inhalt;Einkaufspreis",
            "000100;Konditor Schlagsahne 33%;5 KG;14,05",
            "000409;H-Milch 3,5% 12x1L;12 ST;9,00",
            ";Zimt gemahlen Cassia;1 KG;6,49",
        ])

    def serve_auszug_vorlage(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        self.sende_vorlage("musterdatei_kontoauszug.csv", [
            "Buchungstag;Betrag;Beguenstigter/Zahlungspflichtiger;IBAN;Verwendungszweck",
            "02.01.2026;-248,35;Hefe van Haag GmbH & Co. KG;DE12500105170648489890;Rechnung 123456",
            "03.01.2026;1.420,00;Kartenzahlung;;Gutschrift Kasse Schwarzenbek",
        ])

    def serve_import_template(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        content = (
            "Produktname;Kategorie;Gebindegröße;Bezugsquelle\n"
            "Kaffeebecher;Verbrauchsmaterial;Karton à 100 Stück;Großhandel A\n"
            "Servietten;Verbrauchsmaterial;Packung à 250 Stück;Großhandel A\n"
        ).encode("utf-8-sig")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", "attachment; filename=produkt_import_vorlage.csv")
        self.end_headers()
        self.wfile.write(content)

    def serve_time_export(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        month = (query.get("month", [current_month()])[0] or current_month()).strip()
        if not re.match(r"^\d{4}-\d{2}$", month):
            month = current_month()
        filename, data, content_type = build_time_export(month)
        log_time_export(month, filename, "", "erstellt", "Manueller Export wurde heruntergeladen.", auto=False)
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Disposition", f"attachment; filename={filename}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def show_buyer_choice(self):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location:
            return self.redirect("/login")
        order_button = '<a class="button primary" href="/">Shop</a>' if location_can_order(location) else ""
        time_button = '<a class="button primary" href="/standort/zeit">Zeiterfassung</a>' if location_can_time(location) else ""
        body = f"""
        <section class="box narrow choice-box">
            <h2>{esc(location['name'])}</h2>
            <p class="muted">Rolle: {esc(role_label(location.get('role')))}</p>
            <div class="choice-actions">
                {order_button}
                {time_button}
                <a class="button primary" href="/standort/auftraege">Kundenaufträge</a>
                <a class="button primary" href="/standort/produktion">Produktion</a>
            </div>
            {'' if order_button or time_button else '<p class="error">Für diese Rolle ist aktuell kein Bereich freigeschaltet.</p>'}
        </section>
        """
        self.send_html(page("Auswahl", body, buyer_key=buyer_key))

    def show_location_cockpit(self, query=None):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location:
            return self.redirect("/login")
        query = query or {}
        msg = (query.get("msg", [""])[0] or "").strip()
        open_location = (query.get("open_location", [""])[0] or "").strip()
        try:
            week_offset = int((query.get("week", ["0"])[0] or "0").strip())
        except ValueError:
            week_offset = 0
        states = get_cockpit_states(buyer_key)
        state_details = get_cockpit_state_details(buyer_key)
        employee_names = get_time_employee_names(True)
        laufende_inventur = inventur_offen_fuer(buyer_key)
        inventur_banner = ""
        if laufende_inventur:
            con_inv = db()
            gemeldet = con_inv.execute("SELECT von, zeit FROM inventur_meldungen WHERE inventur_id=? AND location_id=? AND unternehmen_id=?",
                                       (laufende_inventur["id"], buyer_key, unternehmen_jetzt())).fetchone()
            con_inv.close()
            inventur_banner = (f'<a class="box inv-banner{" ist-fertig" if gemeldet else ""}" href="/inventur"><span>📋</span><span><b>{esc(laufende_inventur["titel"])}</b>'
                               f'<small>{("Fertig gemeldet von " + esc(gemeldet["von"]) + " – Änderungen sind noch möglich.") if gemeldet else "Bitte das Sortiment zählen. Jetzt starten ›"}</small></span></a>')
        msg_banner = f'<div class="success box narrow">{esc(msg)}</div>' if msg else ""
        inventur_banner = msg_banner + inventur_banner
        employee_options = "".join(f'<option value="{esc(name)}">{esc(name)}</option>' for name in employee_names)
        tasks = []
        for task in normalize_cockpit_tasks(location.get("cockpit_tasks", [])):
            if not task.get("active"):
                continue
            info = state_details.get(("task", task["id"]), {})
            if info.get("state") == "done" and not cockpit_state_is_from_today(info):
                continue
            tasks.append(task)
        cockpit_infos = [item for item in normalize_cockpit_infos(location.get("cockpit_infos", [])) if item.get("active")]
        cockpit_orders = []
        if not is_production_location(location):
            for item in normalize_cockpit_orders(location.get("cockpit_orders", [])):
                if not item.get("active"):
                    continue
                state_info = state_details.get(("order", item["id"]), {})
                if state_info.get("state") == "paid_picked" and not cockpit_state_is_from_today(state_info):
                    continue
                cockpit_orders.append(item)
        task_cards = []
        for task in tasks:
            info = state_details.get(("task", task["id"]), {})
            done = info.get("state") == "done"
            completed_by = info.get("completed_by", "")
            image = f'<img class="cockpit-thumb" src="/uploads/{esc(task["image_filename"])}" alt="">' if task.get("image_filename") else ""
            task_cards.append(
                f"""
                <form method="post" action="/cockpit/task" class="cockpit-item cockpit-task-form {'is-done' if done else ''}">
                    <input type="hidden" name="task_id" value="{esc(task['id'])}">
                    <input type="hidden" name="state" value="{'open' if done else 'done'}">
                    <input type="hidden" name="completed_by" value="">
                    <input type="hidden" name="pin" value="">
                    <button type="submit" class="cockpit-check" aria-label="Aufgabe abhaken">{'✓' if done else ''}</button>
                    <div>{image}<strong>{esc(task['title'])}</strong>{f'<span>erledigt von {esc(completed_by)}</span>' if done and completed_by else ('<span>erledigt</span>' if done else '<span>offen</span>')}</div>
                </form>
                """
            )
        order_section = ""
        order_cards = []
        def cockpit_order_card(item):
            state = states.get(("order", item["id"]), "open")
            image = f'<img class="cockpit-thumb" src="/uploads/{esc(item["image_filename"])}" alt="">' if item.get("image_filename") else ""
            state_label = {
                "paid_picked": "bezahlt & abgeholt",
                "picked_invoice": "abgeholt & Rechnungsstellung",
            }.get(state, "offen")
            return f"""
            <article class="cockpit-order {'is-done' if state != 'open' else ''}">
                <div>
                    {image}
                    <strong>{esc(item['title'])}</strong>
                    {f'<p class="cockpit-abholung">Abholung: {esc(format_iso_date(item["pickup_date"]))}</p>' if item.get("pickup_date") else ''}
                    {f'<p>{esc(item["note"])}</p>' if item.get("note") else ''}
                    <span class="cockpit-state">{esc(state_label)}</span>
                </div>
                <div class="cockpit-order-actions">
                    <form method="post" action="/cockpit/order-state">
                        <input type="hidden" name="order_id" value="{esc(item['id'])}">
                        <input type="hidden" name="state" value="paid_picked">
                        <button class="button" type="submit">bezahlt & abgeholt</button>
                    </form>
                    <form method="post" action="/cockpit/order-state">
                        <input type="hidden" name="order_id" value="{esc(item['id'])}">
                        <input type="hidden" name="state" value="picked_invoice">
                        <button class="button" type="submit">abgeholt & Rechnungsstellung</button>
                    </form>
                    <form method="post" action="/cockpit/order-state">
                        <input type="hidden" name="order_id" value="{esc(item['id'])}">
                        <input type="hidden" name="state" value="open">
                        <button class="button" type="submit">zurücksetzen</button>
                    </form>
                </div>
            </article>
            """
        if is_schwarzenbek_location(location):
            for item in cockpit_orders:
                order_cards.append(cockpit_order_card(item))
            today_iso = berlin_now().date().strftime("%Y-%m-%d")
            production_states = {}
            for source_location in get_locations():
                if normalize_production_jobs(source_location.get("production_jobs", [])):
                    production_states.update(get_cockpit_states(source_location["id"]))
            today_jobs = [
                job for job in ohne_uebernommene_jobs(production_jobs_from_all_locations())
                if job.get("active") and job["section"] in ["eisvitrinen", "eistorten"] and job["due_date"] == today_iso
            ]
            for job in sorted(today_jobs, key=lambda item: (item["section"], item["title"].lower())):
                job_state = production_states.get(("production_job", job["id"]), "open")
                done = job_state == "done"
                image = f'<img class="cockpit-thumb" src="/uploads/{esc(job["image_filename"])}" alt="">' if job.get("image_filename") else ""
                order_cards.append(
                    f"""
                    <form method="post" action="/cockpit/production-job" class="cockpit-order production-job {'is-done' if done else ''}">
                        <input type="hidden" name="job_id" value="{esc(job['id'])}">
                        <input type="hidden" name="state" value="{'open' if done else 'done'}">
                        <button type="submit" class="cockpit-check" aria-label="Auftrag abhaken">{'✓' if done else ''}</button>
                        <div>
                            {image}
                            <strong>{esc(PRODUCTION_SECTIONS.get(job['section'], job['section']))}: {esc(job.get('customer_name') or job['title'])}</strong>
                            {f'<p>{esc(job.get("order_text", ""))}</p>' if job.get("order_text") else ''}
                            {f'<p>{esc(job["note"])}</p>' if job.get("note") else ''}
                            <span class="cockpit-state">{'fertiggestellt' if done else ('angefangen' if job_state == 'started' else 'heute')}</span>
                        </div>
                    </form>
                    """
                )
            order_section = f"""
            <section class="box cockpit-panel">
                <div class="section-head"><div><h2>Kundenabholungen und Aufträge</h2><p class="muted">Hinterlegte Abholungen und heute fällige Eisvitrinen/Eistorten.</p></div><span class="pill">{len(order_cards)}</span></div>
                <div class="cockpit-list">{''.join(order_cards) if order_cards else '<p class="muted">Für diesen Standort sind aktuell keine Bestellungen hinterlegt.</p>'}</div>
            </section>
            """
        elif cockpit_orders:
            for item in cockpit_orders:
                order_cards.append(cockpit_order_card(item))
            order_section = f"""
            <section class="box cockpit-panel">
                <div class="section-head"><div><h2>Kundenabholungen</h2><p class="muted">Status für hinterlegte Abholungen setzen.</p></div><span class="pill">{len(cockpit_orders)}</span></div>
                <div class="cockpit-list">{''.join(order_cards)}</div>
            </section>
            """
        quick_actions = []
        if location_can_order(location):
            quick_actions.append('<a class="button primary" href="/">Shop öffnen</a>')
        if location_can_time(location):
            quick_actions.append('<a class="button primary" href="/standort/zeit">Zeiterfassung öffnen</a>')
        quick_actions.append('<a class="button" href="/beleg">📷 Beleg fotografieren</a>')
        info_cards = []
        for info_item in cockpit_infos:
            image = f'<img class="cockpit-thumb" src="/uploads/{esc(info_item["image_filename"])}" alt="">' if info_item.get("image_filename") else ""
            info_cards.append(
                f"""
                <article class="cockpit-info-card">
                    {image}
                    <strong>{esc(info_item['title'])}</strong>
                    {f'<p>{esc(info_item["text"])}</p>' if info_item.get("text") else ''}
                </article>
                """
            )
        info_section = f"""
            <section class="box cockpit-panel cockpit-info-panel">
                <div class="section-head"><div><h2>Betriebliche Informationen</h2><p class="muted">Wichtige Hinweise für diesen Standort.</p></div><span class="pill">{len(cockpit_infos)}</span></div>
                <div class="cockpit-list">{''.join(info_cards) if info_cards else '<p class="muted">Für diesen Standort sind aktuell keine Infos hinterlegt.</p>'}</div>
            </section>
        """
        production_section = ""
        if is_production_location(location):
            weekday_labels = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]
            week_days = current_workweek(week_offset)
            week_start = week_days[0]
            week_end = week_days[-1]
            active_jobs = [job for job in ohne_uebernommene_jobs(normalize_production_jobs(location.get("production_jobs", []))) if job.get("active")]
            jobs_by_section = {key: [] for key in PRODUCTION_SECTIONS}
            for job in active_jobs:
                jobs_by_section.setdefault(job["section"], []).append(job)

            def production_job_card(job):
                job_info = state_details.get(("production_job", job["id"]), {})
                job_state = job_info.get("state", "open")
                done = job_state == "done"
                started_by = job_info.get("completed_by", "")
                image = f'<img class="cockpit-thumb" src="/uploads/{esc(job["image_filename"])}" alt="">' if job.get("image_filename") else ""
                return f"""
                <article class="production-job {'is-done' if done else ('is-started' if job_state == 'started' else '')}">
                    <div class="production-job-content">
                        {image}
                        <strong>{esc(job.get('customer_name') or job['title'])}</strong>
                        {f'<p>{esc(job.get("order_text", ""))}</p>' if job.get("order_text") else ''}
                        {f'<p>{esc(job["note"])}</p>' if job.get("note") else ''}
                        <span>{'fertiggestellt' if done else (f'angefangen von {esc(started_by)}' if job_state == 'started' and started_by else esc(format_iso_date(job['due_date'])))}</span>
                    </div>
                    <div class="production-job-actions">
                        <form method="post" action="/cockpit/production-job" class="production-start-form">
                            <input type="hidden" name="job_id" value="{esc(job['id'])}">
                            <input type="hidden" name="state" value="started">
                            <input type="hidden" name="completed_by" value="">
                            <button class="button production-start-button" type="submit">Angefangen</button>
                        </form>
                        <form method="post" action="/cockpit/production-job">
                            <input type="hidden" name="job_id" value="{esc(job['id'])}">
                            <input type="hidden" name="state" value="done">
                            <button class="primary production-done-button" type="submit">Fertiggestellt</button>
                        </form>
                    </div>
                </article>
                """

            def production_week(section_key):
                week_columns = []
                for day, label in zip(week_days, weekday_labels):
                    iso = day.strftime("%Y-%m-%d")
                    day_jobs = [job for job in jobs_by_section.get(section_key, []) if job["due_date"] == iso]
                    day_count = len(day_jobs)
                    week_columns.append(
                        f"""
                        <details class="production-day">
                            <summary>
                                <span><strong>{label}</strong><small>{day.strftime('%d.%m.')}</small></span>
                                <b>{day_count}</b>
                            </summary>
                            <div class="production-day-list">{''.join(production_job_card(job) for job in day_jobs) if day_jobs else '<p class="muted">Keine Aufträge</p>'}</div>
                        </details>
                        """
                    )
                return ''.join(week_columns)

            production_section = f"""
            <section class="box production-cockpit">
                <div class="section-head">
                    <div><h2>Produktion</h2><p class="muted">Woche vom {week_start.strftime('%d.%m.%Y')} bis {week_end.strftime('%d.%m.%Y')}</p></div>
                    <div class="table-actions">
                        <a class="button week-arrow" href="/cockpit?week={week_offset - 1}" aria-label="Vorwoche">‹</a>
                        <a class="button" href="/cockpit">Aktuelle Woche</a>
                        <a class="button week-arrow" href="/cockpit?week={week_offset + 1}" aria-label="Folgewoche">›</a>
                    </div>
                </div>
                <details class="category-panel production-panel">
                    <summary>Backen <span>Wochenansicht</span></summary>
                    <div class="production-week">{production_week('backen')}</div>
                </details>
                <details class="category-panel production-panel">
                    <summary>Eisvitrinen <span>Wochenansicht</span></summary>
                    <div class="production-week">{production_week('eisvitrinen')}</div>
                </details>
                <details class="category-panel production-panel">
                    <summary>Eistorten <span>Wochenansicht</span></summary>
                    <div class="production-week">{production_week('eistorten')}</div>
                </details>
            </section>
            """
        heute_iso_text = berlin_now().date().strftime("%Y-%m-%d")
        abholungen_heute = [i for i in cockpit_orders if i.get("pickup_date") == heute_iso_text]
        aufgaben_erledigt = sum(1 for t in tasks if state_details.get(("task", t["id"]), {}).get("state") == "done")
        wochentag = WOCHENTAGE_KURZ[berlin_now().weekday()]
        try:
            _inv_offen = bool(inventur_offen_fuer(buyer_key))
        except Exception:
            _inv_offen = False
        _ungelesen = count_unread_messages("location", buyer_key)
        kacheln_html = nav8.standort_kacheln_html(location_can_time(location), location_can_order(location), _ungelesen, _inv_offen, symbol)
        try:
            _ort = (location["id"], location["name"])
            _heute_liste = aut.heutige_abholungen(_ort)
        except Exception:
            _heute_liste = []
        _zeilen = []
        for e in _heute_liste[:12]:
            produkt = "; ".join((str(int(p["menge"])) + "× " if p.get("menge") else "") + str(p["produkt"]) for p in e["posten"][:2])
            zahl = aut.ZAHL_NAMEN.get(e["zahl_bestaetigt"], "")
            rechnung = '<span class="status-marke warn">Rechnung gewünscht</span>' if e.get("rechnung_noetig") else ""
            zeit = esc(e["abholzeit"]) if e.get("abholzeit") else "–"
            _zeilen.append(
                f'<a class="abholung-zeile" href="/standort/auftrag?id={e["id"]}"><b class="abholung-zeit">{zeit}</b>'
                f'<span class="abholung-text"><b>{esc(e["kunde_name"])}</b><small>{esc(produkt)}</small>'
                f'<span class="abholung-marken">{f"<span class=status-marke>{esc(zahl)}</span>" if zahl else ""}{rechnung}</span></span>'
                '<span class="vw-pfeil" aria-hidden="true">›</span></a>')
        abholungen_html = (f'<section class="box cockpit-panel abholungen-heute"><div class="section-head"><div><h2>Heutige Abholungen</h2>'
                           f'<p class="muted">Antippen zum Bearbeiten: bezahlt, bereits bezahlt oder Rechnung gewünscht.</p></div><span class="pill">{len(_heute_liste)}</span></div>'
                           f'<div class="abholung-liste">{"".join(_zeilen) if _zeilen else "<p class=muted>Heute stehen keine Abholungen an.</p>"}</div></section>')
        _prozent = round(100 * aufgaben_erledigt / len(tasks)) if tasks else 0
        tag_kopf = f"""
        <div class="tag-kopf"><div><h2>Tagesübersicht</h2><p>{esc(location['name'])} · {wochentag}, {berlin_now().strftime('%d.%m.%Y')}</p></div></div>
        {kacheln_html}"""
        body = f"""
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        <div class="task-complete-modal" id="taskCompleteModal" hidden>
            <div class="task-complete-card">
                <h2>Wer hat die Aufgabe erledigt?</h2>
                <label>Personal<select id="taskCompletePerson" size="6">{employee_options}</select></label>
                <label>Persönliche PIN<input id="taskCompletePin" type="password" inputmode="numeric" autocomplete="off" placeholder="{'Pflicht' if bw.pflicht_aktiv() else 'sobald vergeben'}"></label>
                <div class="table-actions">
                    <button class="button" type="button" id="taskCompleteCancel">Abbrechen</button>
                    <button class="primary" type="button" id="taskCompleteConfirm">Speichern</button>
                </div>
            </div>
        </div>
        <div class="task-complete-modal" id="productionStartModal" hidden>
            <div class="task-complete-card">
                <h2>Wer beginnt den Auftrag?</h2>
                <label>Name<input id="productionStartPerson" placeholder="Name eingeben"></label>
                <div class="table-actions">
                    <button class="button" type="button" id="productionStartCancel">Abbrechen</button>
                    <button class="primary" type="button" id="productionStartConfirm">Speichern</button>
                </div>
            </div>
        </div>
        {inventur_banner}
        {tag_kopf}
        <section class="cockpit-grid">
            <section class="box cockpit-panel">
                <div class="section-head"><div><h2>Tagesaufgaben</h2><p class="muted">Zum Erledigen antippen.</p></div><span class="pill">{aufgaben_erledigt}/{len(tasks)}</span></div>
                <div class="aufgaben-balken" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="{_prozent}"><span style="width:{_prozent}%"></span></div>
                <div class="cockpit-list">{''.join(task_cards) if task_cards else '<p class="muted">Für diesen Standort sind aktuell keine Tagesaufgaben hinterlegt.</p>'}</div>
            </section>
            {abholungen_html}
            {order_section}
            {info_section}
        </section>
        {production_section}
        """
        self.send_html(page("Cockpit", body, buyer_key=buyer_key))

    def show_location_orders(self, query=None):
        """Bestellsuche für den Standort: nur die eigenen internen Bestellungen.

        Bewusst ohne Händler, Preise und Einkaufsdaten – der Standort sieht,
        was bestellt wurde und ob es erledigt ist, mehr nicht.
        """
        buyer_key = self.current_buyer_key()
        location = find_location(buyer_key) if buyer_key else None
        if not location:
            return self.redirect("/login")
        query = query or {}
        suche = self.query_text(query, "q")
        eigene = [o for o in get_orders() if o["location"] in (location["name"], location["id"])]
        zeilen = []
        for order in eigene[:200]:
            posten = get_order_items(order["id"])
            text = " ".join(
                [str(order["ordered_by"] or ""), str(order["note"] or ""), str(order["order_number"] or "")]
                + [p["product_name"] for p in posten]
            )
            if suche and not suche_passt(text, suche):
                continue
            erledigt = bool(order["completed_at"])
            liste = "".join(
                f'<li>{p["quantity"]} × {esc(p["product_name"])} <small>{esc(p["package_size"])}</small></li>'
                for p in posten
            ) or "<li class='muted'>Keine Positionen</li>"
            notiz = f'<p class="muted">„{esc(order["note"])}“</p>' if order["note"] else ""
            zeilen.append(
                f'<article class="box"><div class="section-head"><div><h3>{esc(freundliches_datum(order["created_at"]))}</h3>'
                f'<p class="muted">{esc(order["ordered_by"] or "")} · {len(posten)} Positionen</p></div>'
                f'<span class="status {"ok" if erledigt else "offen"}">{"erledigt" if erledigt else "offen"}</span></div>'
                f'{notiz}<ul>{liste}</ul></article>'
            )
        body = f"""
        <div class="tag-kopf"><div><h2>Bestellsuche</h2><p>Eure letzten 200 Bestellungen · Suche nach Artikel, Name oder Notiz</p></div></div>
        <form method="get" action="/meine-bestellungen" class="box" style="display:flex;gap:10px;flex-wrap:wrap">
            <input type="search" name="q" value="{esc(suche)}" placeholder="Zum Beispiel Vanille oder Name" style="flex:1 1 240px">
            <button class="primary" type="submit">Suchen</button>
            {'<a class="button" href="/meine-bestellungen">Zurücksetzen</a>' if suche else ''}
        </form>
        {''.join(zeilen) if zeilen else '<p class="muted box">Keine passenden Bestellungen gefunden.</p>'}
        """
        self.send_html(page("Bestellsuche", body, buyer_key=buyer_key))

    def show_location_message_select(self, query=None):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location:
            return self.redirect("/login")
        employees = get_time_employee_names(True)
        unread_threads = unread_message_recipients(buyer_key)
        unread_names = [
            f"<span>{esc(thread['recipient_name'])} <b>{int(thread.get('unread_location') or 0)}</b></span>"
            for thread in unread_threads
        ]
        employee_buttons = [
            f'<a class="button message-person-button" href="/messages?recipient={quote_plus(name)}#messageChat">{esc(name)}</a>'
            for name in employees
        ]
        body = f"""
        <div class="task-complete-modal message-select-modal">
            <div class="task-complete-card message-select-card">
                <h2>Wer möchte Nachrichten öffnen?</h2>
                <p class="muted">Bitte wähle zuerst den Namen aus. Danach werden nur die Nachrichten dieser Person angezeigt.</p>
                <div class="message-unread-box">
                    <strong>Ungelesene Nachrichten</strong>
                    <div>{''.join(unread_names) if unread_names else '<span>Keine ungelesenen Nachrichten.</span>'}</div>
                </div>
                <div class="message-person-grid">{''.join(employee_buttons) if employee_buttons else '<p class="error">Es sind noch keine Personen angelegt.</p>'}</div>
                <a class="button" href="/cockpit">Zurück zum Cockpit</a>
            </div>
        </div>
        """
        self.send_html(page("Nachrichten auswählen", body, buyer_key=buyer_key))

    def show_location_messages(self, query=None):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location:
            return self.redirect("/login")
        query = query or {}
        msg = (query.get("msg", [""])[0] or "").strip()
        error = (query.get("error", [""])[0] or "").strip()
        selected_recipient = (query.get("recipient", [""])[0] or "").strip()
        employees = get_time_employee_names(True)
        if not selected_recipient or selected_recipient not in employees:
            return self.redirect("/messages/select")
        messages = get_cockpit_messages(buyer_key, selected_recipient, mark_read_for="location")
        chat_rows = []
        for message in messages:
            own = message["sender_role"] == "location"
            chat_rows.append(
                f"""
                <article class="chat-message {'own' if own else 'other'}">
                    <strong>{esc(message['sender_name'])}</strong>
                    <p>{esc(message['message'])}</p>
                    <span>{esc(message['created_at'])}</span>
                </article>
                """
            )
        reply_form = ""
        if selected_recipient:
            reply_form = f"""
            <form method="post" action="/messages/send" class="message-compose" data-preserve-scroll>
                <input type="hidden" name="recipient_name" value="{esc(selected_recipient)}">
                <label>Nachricht<textarea name="message" rows="4" required placeholder="Nachricht schreiben"></textarea></label>
                <button class="primary" type="submit">Senden</button>
            </form>
            """
        body = f"""
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        {f'<div class="error box narrow">{esc(error)}</div>' if error else ''}
        <section class="box">
            <div class="section-head">
                <div><h2>Nachrichten für {esc(selected_recipient)}</h2><p class="muted">Hier werden nur Nachrichten von oder für diese Person angezeigt.</p></div>
                <div class="table-actions">
                    <a class="button" href="/messages/select">Person wechseln</a>
                    <a class="button" href="/cockpit">Zurück zum Cockpit</a>
                </div>
            </div>
        </section>
        <section class="message-layout message-layout-single" id="messageChat">
            <div class="box message-chat">
                <h2>{esc(selected_recipient) if selected_recipient else 'Chat'}</h2>
                <div class="chat-list">{''.join(chat_rows) if chat_rows else '<p class="muted">Noch keine Nachrichten für diese Person.</p>'}</div>
                {reply_form}
            </div>
        </section>
        """
        self.send_html(page("Nachrichten", body, buyer_key=buyer_key))

    def show_time_form(self, error="", query=None):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location or not location_can_time(location):
            return self.redirect("/")
        query = query or {}
        msg = (query.get("msg", [""])[0] or "").strip()
        limit_minutes = location_time_limit_minutes(location)
        end_options = '<option value="">Bitte auswählen</option>' + option_html(recent_end_time_options(limit_minutes))
        employee_names = get_time_employee_names(True)
        employee_options = '<option value="">Bitte auswählen</option>' + option_html(employee_names)
        employee_field = (
            f'<label>Mitarbeiter *<select name="employee_name" required>{employee_options}</select></label>'
            if employee_names
            else '<div class="error full">Es sind noch keine Personen für die Zeiterfassung angelegt. Bitte im Adminbereich unter Personen mindestens eine Person anlegen.</div>'
        )
        submit_disabled = "" if employee_names else " disabled"
        order_link = '<a class="button" href="/">Zum Shop</a>' if location_can_order(location) else ""
        body = f"""
        {f'<div class="error">{esc(error)}</div>' if error else ''}
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        <section class="box">
            <div class="section-head">
                <div>
                    <h2>Zeiterfassung</h2>
                    <p class="muted">Standort: {esc(location['name'])} · Datum: {esc(today_iso())}</p>
                </div>
                {order_link}
            </div>
            <form method="post" action="/time" class="two time-form">
                {employee_field}
                <label>Einsatzort / Filiale *<input name="work_location" required value="{esc(location['name'])}" placeholder="z. B. Schwarzenbek"></label>
                <label>Anfangszeit *<input name="start_time" type="time" required></label>
                <label>Endzeit *<select name="end_time" required>{end_options}</select></label>
                <label class="full">Besondere Vorkommnisse<textarea name="note" rows="4" placeholder="Optional"></textarea></label>
                <button class="primary" type="submit"{submit_disabled}>Zeiterfassung speichern</button>
            </form>
            <p class="muted">Endzeiten zeigen nur das aktuelle 2-Stunden-Fenster und bleiben zusätzlich durch Uhrzeit und maximale Standort-Endzeit begrenzt.</p>
        </section>
        """
        self.send_html(page("Zeiterfassung", body, buyer_key=buyer_key))

    def ap09_rechte_fehlen(self, path):
        """AP09: Alle Rechte, die diese Adresse verlangt (z. B. Kalkulation UND Einkaufspreise) – hier vor allen anderen Wegen geprüft."""
        if not self.is_admin():
            return False
        if vap10.gesperrt(path, unternehmen_jetzt()):       # AP10: die Buchhaltung gehört genau einem Unternehmen
            return True
        verlangt = vap.rechte_fuer(path) or vap10.rechte_fuer(path) or vap11.rechte_fuer(path)
        if not verlangt:
            # AP13 (Zugangsprüfung F-2): ältere Seiten ohne eigene Rechteprüfung – bisher genügte jede Anmeldung (auch ohne jedes Recht)
            verlangt = zugs.altseiten_recht(path)
        if not verlangt:
            return False
        return not all(self.darf(r) for r in verlangt)

    def ap05_recht_fuer(self, path):
        verlangt = vap.rechte_fuer(path) or vap10.rechte_fuer(path) or vap11.rechte_fuer(path)
        if verlangt:
            return verlangt[0]
        if path in vpr.SEITEN or path in vpr.AKTIONEN:
            return "produktion.verwalten"       # AP08
        if path == "/admin/shop/bestellungen" or path in vau.SEITEN or path in vau.AKTIONEN or path == "/admin/auftrag/anhang":
            return "kundenauftraege.verwalten"
        if path.startswith("/admin/kundenbestellung"):
            return "kundenauftraege.verwalten"       # AP07 (R5): Altseiten der Kundenaufträge
        if path == "/admin/shop/aktion":
            return ""           # die Aktion prüft je nach Art selbst (Neu-Übergabe: Kundenaufträge, sonst Sortiment)
        if path == "/admin/shop" or path.startswith("/admin/shop/"):
            return "sortiment.verwalten"
        if path.startswith(BESTELL_VORSILBEN):
            return "bestellungen.verwalten"
        if path in SORTIMENT_PFADE:
            return "sortiment.verwalten"
        return next(iter(zugs.altseiten_recht(path)), "")       # AP13: ältere Seiten (Einstellungen, Standorte, Aufgaben ...)

    def ap05_pdf(self, path, query):
        if not self.is_admin():
            return self.redirect("/admin/login")
        try:
            daten, dateiname = vbw.PDF_SEITEN[path](self, query)
        except vbw.Fehler as exc:
            return self.redirect("/admin/bestellungen?error=" + quote_plus(str(exc)))
        return self.send_bytes(daten, "application/pdf", dateiname, inline=True)

    def ap05_aktion(self, path):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        ziel, msg, fehler = vbw.aktion(self, path, form, self.ap02_wer())
        return self.ap02_zurueck(ziel, msg, fehler)

    def pdf_zugriff(self, pdf_name):
        """AP05: Ein Standort darf nur die PDFs seiner eigenen Bestellungen sehen (nicht die anderer Standorte)."""
        if self.is_admin():
            return True
        schluessel = self.current_buyer_key()
        standort = find_location(schluessel) if schluessel else None
        if not standort:
            return False
        con = db()
        try:
            zeile = con.execute("SELECT 1 FROM orders WHERE pdf_filename=? AND unternehmen_id=? AND location=?",
                                (pdf_name, unternehmen_jetzt(), standort["name"])).fetchone()
        finally:
            con.close()
        return bool(zeile)

    def show_pdf_viewer(self, query=None):
        if not (self.is_admin() or self.current_buyer_key()):
            return self.redirect("/login")
        query = query or {}
        pdf_name = os.path.basename((query.get("file", [""])[0] or "").strip())
        if not pdf_name or not self.pdf_zugriff(pdf_name) or not read_order_pdf_data(pdf_name):
            self.send_error(404, "PDF wurde nicht gefunden.")
            return
        close_href = "/admin/orders" if self.is_admin() else "/"
        body = f"""
        <section class="pdf-viewer-shell">
            <div class="pdf-viewer-bar">
                <strong>{esc(pdf_name)}</strong>
                <div class="pdf-viewer-actions">
                    <a class="button" href="{esc(pdf_direct_href(pdf_name))}" target="_blank" rel="noopener">PDF direkt öffnen / drucken</a>
                    <a class="button primary" href="{esc(pdf_download_href(pdf_name))}">PDF herunterladen</a>
                    <a class="pdf-close-button" href="{close_href}" aria-label="PDF schließen">×</a>
                </div>
            </div>
            <iframe class="pdf-frame" src="/orders/{esc(pdf_name)}" title="PDF Vorschau"></iframe>
        </section>
        """
        self.send_html(page("PDF", body, admin=self.is_admin(), buyer_key=self.current_buyer_key()))

    def show_buyer_login(self, error=""):
        options = "".join(f'<option value="{esc(location["id"])}">{esc(location["name"])} · {esc(role_label(location.get("role")))}</option>' for location in get_locations())
        body = f"""
        {f'<div class="error">{esc(error)}</div>' if error else ''}
        <form class="box narrow" method="post" action="/login">
            <h2>{esc(time_greeting())}</h2>
            <p class="muted">Bitte wähle deinen Standort und melde dich an.</p>
            <label>Standort *<select name="buyer_key" required><option value="">Bitte auswählen</option>{options}</select></label>
            <label>Standort-Passwort
                <span class="password-wrap"><input class="numeric-pin password-field" type="password" name="pin" inputmode="numeric" placeholder="PIN eingeben"><button type="button" class="password-toggle" aria-label="Passwort anzeigen">Anzeigen</button></span>
            </label>
            <button class="primary" type="submit">Einloggen</button>
        </form>"""
        self.send_html(page("Besteller Login", body))

    def show_order_form(self, error="", query=None):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location_data = find_location(buyer_key)
        if not location_can_order(location_data):
            return self.redirect("/standort/zeit" if location_can_time(location_data) else "/choose")

        query = query or {}
        sort = (query.get("sort", ["name_az"])[0] or "name_az").strip()
        category_filter = (query.get("category", [""])[0] or "").strip()
        search_text = (query.get("q", [""])[0] or "").strip()
        # Alle Produkte werden ausgeliefert; Suche und Warengruppen filtern
        # direkt im Browser (static/shop.js), ohne die Seite neu zu laden.
        all_order_products = get_products(True, buyer_key=buyer_key, sort=sort)
        categories = get_categories_for_buyer(buyer_key)
        location_name = location_data["name"] if location_data else buyer_label(buyer_key)
        # AP05: „heute schon bestellt“ nach Berliner Kalendertag (statt aller offenen Mengen)
        _con = db()
        heute_bestellt = bw.heute_bestellt(_con, unternehmen_jetzt(), location_name)
        _con.close()
        vorgang_id = bw.neue_vorgang_id()
        pin_modus = bw.pflicht_aktiv()
        contact_name = (location_data or {}).get("contact_name", "").strip()
        role_text = role_label((location_data or {}).get("role"))
        greeting = f"Moin Moin, {esc(contact_name)}" if contact_name else "Moin Moin"

        min_stock_items = get_min_stock_items_for_location(location_data, buyer_key=buyer_key)
        min_stock_html = ""
        if min_stock_items:
            min_stock_cards = "".join(
                f"""
                <article class="min-stock-info-card">
                    <strong>{esc(item['product']['name'])}</strong>
                    <span>{esc(category_text(product_categories(item['product'])))}</span>
                    <small>{esc(item['product']['package_size'])} · {esc(item['product']['source'])}</small>
                    <b>{esc(item['quantity'])} mindestens bestellen</b>
                    <button class="button min-stock-cart-button" type="button" data-product-id="{item['product']['id']}">1 in den Warenkorb</button>
                </article>
                """
                for item in min_stock_items
            )
            min_stock_html = f"""
            <details class="shop-mindest">
                <summary>Mindestbestellmengen <span>{len(min_stock_items)}</span></summary>
                <p class="muted">Orientierung für {esc(location_name)}.</p>
                <div class="min-stock-info-grid">{min_stock_cards}</div>
            </details>
            """

        logo_farben = ["#C44D49", "#D8A69F", "#F0C072", "#AABDCE", "#5A7290"]
        zeichen = {
            "becher & verpackung": "🥤", "variegato & saucen": "🍯", "aromen & pasten": "🍦",
            "getränke": "🧃", "toppings": "🍒", "früchte & füllungen": "🍓", "reinigung": "🧽",
            "milchprodukte & eier": "🥛", "backzutaten": "🌾", "nüsse & marzipan": "🌰",
            "schokolade & kuvertüre": "🍫", "schnecken b2b": "🥐", "tk": "❄️", "eis": "🍨",
            "crumbie b2b": "🧁", "tüten & waffeln": "🥠", "frische": "🍌", "kaffee & co": "☕",
            "backwaren": "🍪", "süßwaren": "🍬", "kakao": "🤎", "backmischungen": "🥣",
            "geräte & zubehör": "🥄", "divers": "📦",
        }
        reihenfolge = list(categories)

        def erste_gruppe(p):
            cats = product_categories(p)
            return cats[0] if cats else "Weitere"

        def farbe(gruppe):
            nummer = reihenfolge.index(gruppe) if gruppe in reihenfolge else len(reihenfolge)
            return logo_farben[nummer % len(logo_farben)]

        def product_card(p):
            cats = product_categories(p)
            gruppe = erste_gruppe(p)
            f = farbe(gruppe)
            bild = f'<span aria-hidden="true">{zeichen.get(gruppe.lower(), "📦")}</span>'
            if p["image_filename"]:
                bild += f'<img src="/uploads/{esc(p["image_filename"])}" alt="" loading="lazy" onerror="this.remove()">'
            heute_eintrag = heute_bestellt.get(p["id"])
            status_badge = (
                f'<div class="heute-bestellt-badge" role="status"><b>✓ {esc(bw.markierung_text(heute_eintrag))}</b></div>'
                if heute_eintrag else ""
            )
            card_class = "product-card heute-bestellt" if heute_eintrag else "product-card"
            suchtext = f"{p['name']} {p['package_size']} {' '.join(cats)} {p['source'] or ''}"
            return f"""
            <article class="{card_class}" data-product-id="{p['id']}" data-product-name="{esc(p['name'])}" data-product-package="{esc(p['package_size'])}" data-kategorien="{esc('|'.join(cats))}" data-suche="{esc(suchtext)}">
                <div class="pk-bild" style="--pk-farbe:{f}">{bild}</div>
                {status_badge}
                <div class="pk-text"><h3>{esc(p['name'])}</h3><p>{esc(p['package_size'])}</p></div>
                <button type="button" class="qty-plus pk-hinzu" data-product-id="{p['id']}">Hinzufügen</button>
                <div class="quantity-control" aria-label="Menge für {esc(p['name'])}">
                    <button type="button" class="qty-minus" data-product-id="{p['id']}" aria-label="weniger">−</button>
                    <input class="qty-display" type="number" data-product-id="{p['id']}" min="0" max="{MAX_ORDER_QUANTITY}" step="1" value="0" inputmode="numeric" aria-label="Menge">
                    <button type="button" class="qty-plus" data-product-id="{p['id']}" aria-label="mehr">+</button>
                </div>
            </article>"""

        hidden_products = {str(p["id"]): p for p in all_order_products}
        for item in min_stock_items:
            hidden_products[str(item["product"]["id"])] = item["product"]
        hidden_qty_inputs = "".join(
            f'<input type="hidden" name="qty_{p["id"]}" id="qty_{p["id"]}" value="0" data-product-id="{p["id"]}" data-product-name="{esc(p["name"])}" data-product-package="{esc(p["package_size"])}">'
            for p in hidden_products.values()
        )

        nach_gruppe = {}
        for p in all_order_products:
            nach_gruppe.setdefault(erste_gruppe(p), []).append(p)
        gruppen_folge = [g for g in reihenfolge if g in nach_gruppe] + [g for g in nach_gruppe if g not in reihenfolge]
        anzahl_je_gruppe = {g: 0 for g in reihenfolge}
        for p in all_order_products:
            for c in product_categories(p):
                anzahl_je_gruppe[c] = anzahl_je_gruppe.get(c, 0) + 1

        chips = f'<button type="button" class="shop-chip" data-gruppe="" aria-pressed="true">Alle <span>{len(all_order_products)}</span></button>' + "".join(
            f'<button type="button" class="shop-chip" data-gruppe="{esc(g)}" aria-pressed="false">{zeichen.get(g.lower(), "")} {esc(g)} <span>{anzahl_je_gruppe.get(g, 0)}</span></button>'
            for g in reihenfolge if anzahl_je_gruppe.get(g, 0)
        )
        abschnitte = "".join(
            f"""<section class="shop-abschnitt" data-gruppe="{esc(g)}">
                <h3 class="shop-abschnitt-titel">{esc(g)} <span>{len(nach_gruppe[g])}</span></h3>
                <div class="shop-gitter">{''.join(product_card(p) for p in nach_gruppe[g])}</div>
            </section>"""
            for g in gruppen_folge
        )
        if not all_order_products:
            abschnitte = '<p class="shop-leer">Für diesen Standort sind noch keine Produkte sichtbar.</p>'

        streifen = "".join(f'<i style="background:{c}"></i>' for c in logo_farben)
        if pin_modus:
            pin_feld_html = (
                '<label>Deine persönliche PIN *<input name="pin" type="password" inputmode="numeric" pattern="[0-9]*" '
                'minlength="4" maxlength="6" autocomplete="off" required placeholder="PIN eingeben" class="pin-eingabe"></label>'
                '<p class="muted">Mit der PIN erkennt das System, wer bestellt. Die PIN bekommst du vom Chef.</p>'
            )
        else:
            # Übergang: solange noch keine PIN vergeben ist, bleibt die Namenseingabe wie bisher.
            pin_feld_html = '<label>Name des Bestellers *<input name="ordered_by" required placeholder="Name eingeben"></label>'
        body = f"""
        {f'<div class="error">{esc(error)}</div>' if error else ''}
        <div class="shop" data-start-suche="{esc(search_text)}" data-start-gruppe="{esc(category_filter)}">
            <header class="shop-kopf">
                <p class="shop-augenbraue">{esc(location_name)} · {esc(role_text)}</p>
                <h2 class="shop-titel">Bestellen</h2>
                <div class="shop-streifen">{streifen}</div>
                <p class="shop-gruss">{greeting}</p>
            </header>
            <form method="get" action="/" class="shop-suche" role="search">
                <span aria-hidden="true">🔍</span>
                <input id="shopSuche" name="q" type="search" value="{esc(search_text)}" placeholder="Produkt suchen …" autocomplete="off" enterkeyhint="search" aria-label="Produkt suchen">
            </form>
            <div class="shop-chips" id="shopChips">{chips}</div>
            <form method="post" action="/order" enctype="multipart/form-data">
                {hidden_qty_inputs}
                <input type="hidden" name="location" value="{esc(buyer_key)}">
                <input type="hidden" name="vorgang_id" value="{vorgang_id}">
                {min_stock_html}
                <div class="shop-flaeche">
                    <div class="shop-produkte" id="shopProdukte">
                        <p class="shop-treffer" id="shopTreffer" aria-live="polite"></p>
                        {abschnitte}
                        <p class="shop-leer" id="shopLeer" hidden>Nichts gefunden. Tippe weniger Buchstaben oder wähle eine andere Gruppe.</p>
                    </div>
                    <aside class="shop-seitenkorb" aria-label="Warenkorb">
                        <h2>Warenkorb</h2>
                        <span id="sidebarOrderCount" class="order-count">0 Positionen</span>
                        <div id="cartSidebarItems" class="cart-sidebar-items"></div>
                    </aside>
                </div>
                <div class="shop-korbleiste" id="shopKorbleiste" data-leer="1">
                    <div class="shop-korbleiste-text"><b id="orderCount">0 Positionen</b><span>im Warenkorb</span></div>
                    <button id="reviewOrder" class="shop-korbleiste-knopf" type="button">Prüfen →</button>
                </div>
                <section id="cartReview" class="cart-review" hidden>
                    <div class="cart-card">
                        <div class="cart-card-head">
                            <h2>Warenkorb</h2>
                            <button type="button" id="cartMinimize" class="cart-minimize" aria-label="Warenkorb minimieren" title="Zurück zur Bestellung">−</button>
                        </div>
                        <p class="muted">Standort: {esc(location_name)}. Bitte prüfe deine Bestellung und ergänze die Bestelldaten.</p>
                        <div id="cartItems"></div>
                        <section class="cart-details">
                            <h3>Bestelldaten</h3>
                            {pin_feld_html}
                            <label>Bemerkung / Freitext<textarea name="note" rows="3" placeholder="Optionale Hinweise"></textarea></label>
                            <fieldset class="visibility-box">
                                <legend>Bild zur Bestellung</legend>
                                <label>Bild zur Bestellung hinzufügen<input type="file" name="order_image" accept="image/*"></label>
                                <p class="muted">Optional, zum Beispiel für Notizen, Schäden oder Lagerbestand. Maximal 10 MB.</p>
                            </fieldset>
                        </section>
                        <div class="cart-actions">
                            <button type="button" id="cartCancel">Weiter einkaufen</button>
                            <button class="button-yellow" type="button" id="cartSubmit">Bestellung absenden</button>
                        </div>
                    </div>
                </section>
            </form>
        </div>
        <script src="/static/shop.js?v={ASSET_VERSION}" defer></script>"""
        self.send_html(page("Bestellen", body, buyer_key=buyer_key))

    # ---------------- AP02: Verwaltungsseiten ----------------

    def zeige_ap02_seite(self, path, query):
        if not self.is_admin():
            return self.redirect("/admin/login")
        recht = AP02_SEITEN[path][1]
        if recht and not self.darf(recht):
            return self.send_html(page(
                "Kein Zugriff",
                "<div class='error box narrow'><p>Für diesen Bereich fehlt die "
                "Berechtigung. Die Geschäftsführung kann sie unter Benutzer "
                "vergeben.</p><p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>",
                admin=True), 403)
        bauer = getattr(vws, AP02_SEITEN[path][0])
        return self.send_html(page(AP02_SEITEN[path][2], bauer(self, query), admin=True))

    # ---------------- AP04: Artikel, Lieferanten, Prüfliste ----------------

    def zeige_ap04_seite(self, path, query):
        if not self.is_admin():
            return self.redirect("/admin/login")
        if not self.darf(AP04_RECHT):
            return self.send_html(page(
                "Kein Zugriff",
                "<div class='error box narrow'><p>Für Artikel und Lieferanten fehlt die Berechtigung "
                "„Sortiment verwalten“.</p><p><a class=\"button\" href=\"/admin\">Zurück</a></p></div>",
                admin=True), 403)
        return self.send_html(page("Artikel und Lieferanten", vst.SEITEN[path](self, query), admin=True))

    def ap04_aktion(self, path):
        if not self.is_admin():
            return self.redirect("/admin/login")
        if not self.darf(AP04_RECHT):
            return self.redirect("/admin?error=" + quote_plus("Für Artikel und Lieferanten fehlt die Berechtigung."))
        form = self.read_form()
        ziel, msg, fehler = vst.aktion(self, path, form, self.ap02_wer())
        return self.ap02_zurueck(ziel, msg, fehler)

    def ap07_standort(self):
        schluessel = self.current_buyer_key()
        ort = find_location(schluessel) if schluessel else None
        return (schluessel, ort["name"]) if ort else None

    def ap07_standort_seite(self, path, query):
        ort = self.ap07_standort()
        if not ort:
            return self.redirect("/login")
        koerper = vau.standort_start(ort, query) if path == "/standort/auftraege" else vau.standort_detail(ort, query)
        return self.send_html(page("Kundenaufträge", koerper, buyer_key=ort[0]))

    def ap08_standort_seite(self, query):
        ort = self.ap07_standort()
        if not ort:
            return self.redirect("/login")
        return self.send_html(page("Produktion", vpr.standort_seite(ort, query), buyer_key=ort[0]))

    def ap12_get(self, path, query):
        """AP12: Seiten und Schnittstellen der Benachrichtigungszentrale und der globalen Suche."""
        if not self.is_admin():
            if path.startswith("/api/"):
                return self.send_json({"ok": False, "error": "Nicht angemeldet."}, 401)
            if path == "/admin/benachrichtigungen/oeffnen" and (query.get("id", [""])[0] or "").isdigit():
                # Wer eine Push-Nachricht antippt, aber abgemeldet ist, meldet sich an und landet danach bei der Meldung.
                self.send_response(303)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Set-Cookie", f"op_weiter={quote_plus('/admin/benachrichtigungen/oeffnen?id=' + query['id'][0])}; HttpOnly; SameSite=Lax; Path=/; Max-Age=600" + ("; Secure" if self.sicher() else ""))
                self.send_header("Location", "/admin/login")
                self.end_headers()
                return None
            return self.redirect("/admin/login")
        if path == "/api/suche":
            daten, status = vap12.api_suche(self, query)
            return self.send_json(daten, status)
        if path == "/api/benachrichtigungen/zaehler":
            daten, status = vap12.api_zaehler(self, query)
            return self.send_json(daten, status)
        if path == "/api/benachrichtigungen/konfig":
            daten, status = vap12.api_konfig(self, query)
            return self.send_json(daten, status)
        if path == "/admin/benachrichtigungen/oeffnen":
            return self.redirect(vap12.oeffnen(self, query))
        try:
            inhalt = vap12.SEITEN[path](self, query)
        except Exception as fehler:
            print(f"[AP12] Fehler auf {path}: {fehler!r}", flush=True)
            import traceback as _tb
            _tb.print_exc()
            return self.send_html(page("Benachrichtigungen", '<section class="box"><h2>Diese Seite konnte nicht angezeigt werden</h2><p>Es ist ein Fehler aufgetreten. Es wurde nichts verändert.</p></section>', admin=True), status=500)
        return self.send_html(page(vap12.TITEL.get(path, "Benachrichtigungen"), inhalt, admin=True))

    def ap12_api_post(self, path):
        if not self.is_admin():
            return self.send_json({"ok": False, "error": "Nicht angemeldet."}, 401)
        payload = self.read_json_payload(max_bytes=MAX_PUSH_SUBSCRIPTION_BYTES)
        daten, status = (vap12.api_geraet if path.endswith("/geraet") else vap12.api_geraet_entfernen)(self, payload)
        return self.send_json(daten, status)

    def ap12_weiter_ziel(self):
        """Ziel nach der Anmeldung (nur eigene Verwaltungsadressen, einmalig)."""
        roh = unquote(self.cookie_wert("op_weiter") or "")
        if roh.startswith("/admin/benachrichtigungen/oeffnen?id=") and roh[len("/admin/benachrichtigungen/oeffnen?id="):].isdigit():
            return roh
        return ""

    def ap11_standort_seite(self, query):
        """AP11: PIN-Zeiterfassung am Standortgerät. Nur angemeldete Standorte mit freigeschalteter Zeiterfassung."""
        ort = self.ap07_standort()
        if not ort or not location_can_time(find_location(ort[0])):
            return self.redirect("/login" if not ort else "/")
        return self.send_html(page("Zeiterfassung", vap11.standort_seite(ort, query), buyer_key=ort[0]))

    def ap11_standort_aktion(self):
        ort = self.ap07_standort()
        if not ort or not location_can_time(find_location(ort[0])):
            return self.redirect("/login" if not ort else "/")
        return self.send_html(page("Zeiterfassung", vap11.standort_post(ort, self.read_form()), buyer_key=ort[0]))

    def ap08_standort_aktion(self):
        ort = self.ap07_standort()
        if not ort:
            return self.redirect("/login")
        ziel, msg, fehler = vpr.standort_aktion(ort, self.read_form())
        return self.ap02_zurueck(ziel, msg, fehler)

    def ap07_standort_aktion(self, path):
        ort = self.ap07_standort()
        if not ort:
            return self.redirect("/login")
        ziel, msg, fehler = vau.standort_aktion(ort, path, self.read_form())
        return self.ap02_zurueck(ziel, msg, fehler)

    def ap02_zurueck(self, ziel, msg="", fehler=""):
        teile = []
        if msg:
            teile.append("msg=" + quote_plus(msg))
        if fehler:
            teile.append("error=" + quote_plus(fehler))
        return self.redirect(ziel + (("&" if "?" in ziel else "?") + "&".join(teile) if teile else ""))

    def ap02_wer(self):
        person = self.angemeldeter_benutzer()
        return person["email"] if person else "Notzugang PIN"

    def ap02_aktion(self, path):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        wer = self.ap02_wer()
        unternehmen = self.aktuelles_unternehmen()

        def pruefe(recht):
            return self.darf(recht)

        # ---------------- Datensicherung ----------------
        if path.startswith("/admin/sicherung"):
            if not pruefe("sicherung.verwalten"):
                return self.ap02_zurueck("/admin/sicherung", fehler="Dafür fehlt die Berechtigung.")
            if path == "/admin/sicherung/erzeugen":
                eintrag = sic.erzeugen(art="manuell", durch=wer)
                sich.protokollieren(wer, "sicherung", eintrag["id"], "Sicherung erzeugt",
                                    nachher="erfolgreich" if eintrag["erfolg"] else eintrag["fehler"],
                                    unternehmen_id=unternehmen)
                if eintrag["erfolg"]:
                    return self.ap02_zurueck("/admin/sicherung", msg="Sicherung erstellt.")
                return self.ap02_zurueck("/admin/sicherung", fehler="Sicherung fehlgeschlagen: " + eintrag["fehler"])
            if path == "/admin/sicherung/pruefen":
                kennung = self.form_value(form, "id")
                try:
                    bericht = sic.pruefwiederherstellung(kennung)
                except Exception as fehler:
                    return self.ap02_zurueck("/admin/sicherung", fehler=f"Prüfung nicht möglich: {fehler}")
                sich.protokollieren(wer, "sicherung", kennung, "Wiederherstellung geprüft",
                                    nachher="bestanden" if bericht["erfolg"] else "nicht bestanden",
                                    unternehmen_id=unternehmen)
                kurz = {k: bericht[k] for k in
                        ("erfolg", "dateien", "meldungen", "datenbanken", "pruefungen")}
                return self.redirect("/admin/sicherung?bericht=" + quote_plus(json.dumps(kurz, ensure_ascii=False)))
            if path == "/admin/sicherung/download":
                in_ordnung, grund = self.erneut_bestaetigt(form)
                if not in_ordnung:
                    return self.ap02_zurueck("/admin/sicherung", fehler=grund)
                from contextlib import ExitStack
                with ExitStack() as stack:
                    try:
                        datei, groesse, dateiname = stack.enter_context(sic.download_datei(
                            self.form_value(form, "id"), self.form_value(form, "kennwort")
                        ))
                    except Exception as fehler:
                        return self.ap02_zurueck("/admin/sicherung", fehler=str(fehler))
                    sich.protokollieren(wer, "sicherung", self.form_value(form, "id"),
                                        "Sicherung heruntergeladen", unternehmen_id=unternehmen)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(groesse))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(dateiname)}")
                    self.end_headers()
                    while True:
                        block = datei.read(1024 * 1024)
                        if not block:
                            break
                        self.wfile.write(block)
                    return
            if path == "/admin/sicherung/schluessel":
                in_ordnung, grund = self.erneut_bestaetigt(form)
                if not in_ordnung:
                    return self.ap02_zurueck("/admin/sicherung", fehler=grund)
                try:
                    daten, dateiname, gefunden = sic.schluessel_sicherung(self.form_value(form, "kennwort"))
                except Exception as fehler:
                    return self.ap02_zurueck("/admin/sicherung", fehler=str(fehler))
                sich.protokollieren(wer, "sicherung", ", ".join(gefunden),
                                    "Schlüssel getrennt gesichert", unternehmen_id=unternehmen)
                return self.send_bytes(daten, "application/octet-stream", dateiname, inline=False)

        # ---------------- Benutzer ----------------
        if path.startswith("/admin/benutzer"):
            if not pruefe("benutzer.verwalten"):
                return self.ap02_zurueck("/admin/benutzer", fehler="Dafür fehlt die Berechtigung.")
            if path == "/admin/benutzer/neu":
                try:
                    neue_id = sich.benutzer_anlegen(
                        self.form_value(form, "email"), self.form_value(form, "name"),
                        self.form_value(form, "passwort"), self.form_value(form, "rolle"),
                        int(self.form_value(form, "unternehmen_id", "1") or 1),
                        muss_wechseln=bool(self.form_value(form, "muss_wechseln")),
                    )
                except Exception as fehler:
                    return self.ap02_zurueck("/admin/benutzer", fehler=f"Konto nicht angelegt: {fehler}")
                sich.protokollieren(wer, "benutzer", self.form_value(form, "email"),
                                    "Konto angelegt", nachher=self.form_value(form, "rolle"),
                                    unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/benutzer", msg="Konto angelegt.")
            if path == "/admin/benutzer/rolle":
                try:
                    sich.rolle_setzen(
                        int(self.form_value(form, "benutzer_id")),
                        int(self.form_value(form, "unternehmen_id", "1") or 1),
                        self.form_value(form, "rolle"),
                    )
                except Exception as fehler:
                    return self.ap02_zurueck("/admin/benutzer", fehler=str(fehler))
                sich.protokollieren(wer, "benutzer", self.form_value(form, "benutzer_id"),
                                    "Rolle gesetzt", nachher=self.form_value(form, "rolle"),
                                    unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/benutzer", msg="Rolle gesetzt.")
            if path == "/admin/benutzer/standorte":
                try:
                    ziel_ = int(self.form_value(form, "benutzer_id"))
                    unt_ = int(self.form_value(form, "unternehmen_id", "1") or 1)
                    gewaehlt_ = [o for o in mand.standorte_von(unt_) if self.form_value(form, "standort_" + o) == "1"]
                    zugs.setzen(ziel_, unt_, gewaehlt_, erlaubt=mand.standorte_von(unt_))
                    sich.sitzungen_widerrufen(benutzer_id=ziel_)
                except Exception as fehler:
                    return self.ap02_zurueck("/admin/benutzer", fehler=str(fehler))
                sich.protokollieren(wer, "benutzer", self.form_value(form, "benutzer_id"),
                                    "Standortzuordnung gesetzt", nachher=",".join(gewaehlt_), unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/benutzer", msg="Standorte gespeichert. Offene Sitzungen der Person wurden beendet.")
            if path == "/admin/benutzer/passwort":
                in_ordnung, grund = self.erneut_bestaetigt(form)
                if not in_ordnung:
                    return self.ap02_zurueck("/admin/benutzer", fehler=grund)
                passwort = self.form_value(form, "passwort")
                if len(passwort) < 10:
                    return self.ap02_zurueck("/admin/benutzer", fehler="Das Passwort braucht mindestens 10 Zeichen.")
                benutzer_id = int(self.form_value(form, "benutzer_id"))
                sich.passwort_setzen(benutzer_id, passwort, muss_wechseln=True)
                sich.sitzungen_widerrufen(benutzer_id=benutzer_id)
                sich.protokollieren(wer, "benutzer", str(benutzer_id),
                                    "Passwort gesetzt, alle Sitzungen beendet",
                                    unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/benutzer", msg="Passwort gesetzt. Offene Sitzungen wurden beendet.")
            if path == "/admin/benutzer/status":
                in_ordnung, grund = self.erneut_bestaetigt(form)
                if not in_ordnung:
                    return self.ap02_zurueck("/admin/benutzer", fehler=grund)
                benutzer_id = int(self.form_value(form, "benutzer_id"))
                aktiv = self.form_value(form, "aktiv") == "1"
                sich.benutzer_abschalten(benutzer_id, aktiv)
                sich.protokollieren(wer, "benutzer", str(benutzer_id),
                                    "Konto eingeschaltet" if aktiv else "Konto abgeschaltet",
                                    unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/benutzer", msg="Gespeichert.")

        # ---------------- Zweiter Schritt ----------------
        if path.startswith("/admin/zwei-faktor"):
            person = self.angemeldeter_benutzer()
            if not person:
                return self.ap02_zurueck("/admin/zwei-faktor", fehler="Nur mit einem persönlichen Konto möglich.")
            if path == "/admin/zwei-faktor/an":
                geheim = self.form_value(form, "geheim")
                richtig, _ = sich.pruefen(self.form_value(form, "passwort"), person["passwort"])
                if not richtig:
                    return self.redirect("/admin/zwei-faktor?geheim=" + quote_plus(geheim)
                                         + "&error=" + quote_plus("Das eigene Passwort stimmt nicht."))
                if not sich.totp_pruefen(geheim, self.form_value(form, "code")):
                    return self.redirect("/admin/zwei-faktor?geheim=" + quote_plus(geheim)
                                         + "&error=" + quote_plus("Der Code stimmt nicht. Bitte den aktuellen Code aus der App eingeben."))
                con = sich.db()
                try:
                    with dbk.transaktion(con):
                        con.execute("UPDATE sich_benutzer SET totp_geheim=?, totp_aktiv=1 WHERE id=?",
                                    (geheim, person["id"]))
                finally:
                    con.close()
                codes = sich.codes_neu(person["id"])
                sich.protokollieren(wer, "sicherheit", person["email"],
                                    "Zweiter Schritt eingeschaltet", unternehmen_id=unternehmen)
                return self.redirect("/admin/zwei-faktor?codes=" + quote_plus(",".join(codes))
                                     + "&msg=" + quote_plus("Zweiter Schritt ist aktiv."))
            if path == "/admin/zwei-faktor/aus":
                richtig, _ = sich.pruefen(self.form_value(form, "passwort"), person["passwort"])
                if not richtig:
                    return self.ap02_zurueck("/admin/zwei-faktor", fehler="Das eigene Passwort stimmt nicht.")
                con = sich.db()
                try:
                    with dbk.transaktion(con):
                        con.execute("UPDATE sich_benutzer SET totp_geheim='', totp_aktiv=0 WHERE id=?",
                                    (person["id"],))
                finally:
                    con.close()
                sich.protokollieren(wer, "sicherheit", person["email"],
                                    "Zweiter Schritt abgeschaltet", unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/zwei-faktor", msg="Zweiter Schritt ist aus.")
            if path == "/admin/zwei-faktor/codes":
                codes = sich.codes_neu(person["id"])
                sich.protokollieren(wer, "sicherheit", person["email"],
                                    "Neue Wiederherstellungscodes", unternehmen_id=unternehmen)
                return self.redirect("/admin/zwei-faktor?codes=" + quote_plus(",".join(codes)))

        # ---------------- Geräte ----------------
        if path.startswith("/admin/geraete"):
            if not pruefe("geraete.verwalten"):
                return self.ap02_zurueck("/admin/geraete", fehler="Dafür fehlt die Berechtigung.")
            kennung = self.form_value(form, "id")
            if path == "/admin/geraete/sperren":
                gesperrt = self.form_value(form, "gesperrt") == "1"
                sich.geraet_sperren(kennung, gesperrt)
                sich.protokollieren(wer, "geraete", kennung,
                                    "Gerät gesperrt" if gesperrt else "Gerät freigegeben",
                                    unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/geraete", msg="Gespeichert.")
            if path == "/admin/geraete/loeschen":
                in_ordnung, grund = self.erneut_bestaetigt(form)
                if not in_ordnung:
                    return self.ap02_zurueck("/admin/geraete", fehler=grund)
                sich.geraet_loeschen(kennung)
                sich.protokollieren(wer, "geraete", kennung, "Gerät entfernt",
                                    unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/geraete", msg="Gerät entfernt.")

        # ---------------- Sitzungen ----------------
        if path.startswith("/admin/sitzungen"):
            if path == "/admin/sitzungen/widerrufen":
                sich.sitzung_widerrufen(self.form_value(form, "id"))
                sich.protokollieren(wer, "sicherheit", self.form_value(form, "id"),
                                    "Sitzung beendet", unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/sitzungen", msg="Sitzung beendet.")
            if path == "/admin/sitzungen/alle":
                eigene = self.sitzungs_id()
                for s in sich.sitzungen(nur_offene=True):
                    if s["id"] != eigene:
                        sich.sitzung_widerrufen(s["id"])
                sich.protokollieren(wer, "sicherheit", "alle",
                                    "Alle anderen Sitzungen beendet", unternehmen_id=unternehmen)
                return self.ap02_zurueck("/admin/sitzungen", msg="Alle anderen Sitzungen sind beendet.")

        # ---------------- Unternehmen ----------------
        if path == "/admin/unternehmen/neu":
            if not pruefe("unternehmen.verwalten"):
                return self.ap02_zurueck("/admin/unternehmen", fehler="Dafür fehlt die Berechtigung.")
            in_ordnung, grund = self.erneut_bestaetigt(form)
            if not in_ordnung:
                return self.ap02_zurueck("/admin/unternehmen", fehler=grund)
            try:
                neue_id = mand.anlegen(self.form_value(form, "name"), self.form_value(form, "kurz"))
            except Exception as fehler:
                return self.ap02_zurueck("/admin/unternehmen", fehler=str(fehler))
            sich.protokollieren(wer, "unternehmen", str(neue_id), "Unternehmen angelegt",
                                nachher=self.form_value(form, "name"))
            return self.ap02_zurueck("/admin/unternehmen", msg="Unternehmen angelegt.")

        return self.send_html(page("Unbekannt", "<div class='error box narrow'>Diese Aktion gibt es nicht.</div>",
                                   admin=True), 404)

    def show_admin_login(self, error="", email="", zweiter_faktor=False, msg=""):
        """Anmeldung in der Verwaltung.

        Gibt es schon persönliche Konten, steht das Konto oben und die PIN
        darunter als Notzugang. Gibt es noch keines, bleibt nur die PIN.
        """
        hat_konten = sich.benutzer_anzahl() > 0
        if not hat_konten and not notzugang_eingerichtet():
            return self.zeige_ersteinrichtung(error=error, msg=msg)
        if zweiter_faktor:
            body = f"""
        {f'<div class="error">{esc(error)}</div>' if error else ''}
        <form class="box narrow" method="post" action="/admin/login">
            <h2>Zweiter Schritt</h2>
            <p class="muted">Bitte den sechsstelligen Code aus der Authenticator-App eingeben. Ein Wiederherstellungscode geht auch.</p>
            <input type="hidden" name="email" value="{esc(email)}">
            <label>Passwort
                <span class="password-wrap"><input class="password-field" type="password" name="passwort" autocomplete="current-password" required><button type="button" class="password-toggle" aria-label="Passwort anzeigen">Anzeigen</button></span>
            </label>
            <label>Code<input name="code" inputmode="numeric" autocomplete="one-time-code" required autofocus></label>
            <label class="vw-haken"><input type="checkbox" name="geraet_vertrauen" value="1"> Diesem Gerät {sich.GERAET_VERTRAUEN_TAGE} Tage vertrauen</label>
            <button class="primary" type="submit">Weiter</button>
        </form>"""
            return self.send_html(page("Anmelden", body, buyer_key=self.current_buyer_key()))

        konto_teil = f"""
        <form class="box narrow" method="post" action="/admin/login">
            <h2>Anmelden</h2>
            <label>E-Mail<input type="email" name="email" value="{esc(email)}" autocomplete="username" required></label>
            <label>Passwort
                <span class="password-wrap"><input class="password-field" type="password" name="passwort" autocomplete="current-password" required><button type="button" class="password-toggle" aria-label="Passwort anzeigen">Anzeigen</button></span>
            </label>
            <button class="primary" type="submit">Einloggen</button>
        </form>""" if hat_konten else ""

        pin_teil = ""
        if notzugang_eingerichtet():
            pin_teil = f"""
        <form class="box narrow" method="post" action="/admin/login">
            <h2>Notfallzugang</h2>
            <p class="muted vw-klein">Nur falls die Anmeldung mit dem Konto nicht
               geht. Darüber sind <b>nur</b> Konten und Datensicherung erreichbar,
               keine Geschäftsdaten. Jede Nutzung wird protokolliert.</p>
            <label>Notfall-PIN
                <span class="password-wrap"><input class="password-field" type="password" name="pin" required><button type="button" class="password-toggle" aria-label="Passwort anzeigen">Anzeigen</button></span>
            </label>
            <button type="submit">Notfallzugang</button>
        </form>"""
        warnung = notzugang_hinweis()
        body = f"""
        {f'<div class="error">{esc(error)}</div>' if error else ''}
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        {f'<div class="box narrow muted vw-klein">{esc(warnung)}</div>' if warnung else ''}
        {konto_teil}
        {pin_teil}"""
        self.send_html(page("Anmelden", body, buyer_key=self.current_buyer_key()))

    def zeige_ersteinrichtung(self, error="", msg=""):
        """Geführte Ersteinrichtung, wenn es noch keinen Zugang gibt.

        Erscheint nur, solange **kein** Konto und **kein** Notfallzugang
        eingerichtet ist. Damit nicht ein Fremder aus dem Netz das erste
        Konto anlegt, braucht es den Einrichtungsschlüssel, der beim
        Programmstart im Serverprotokoll steht und zusätzlich in der Datei
        `ersteinrichtung.txt` neben den Daten liegt.
        """
        body = f"""
        {f'<div class="error box narrow">{esc(error)}</div>' if error else ''}
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        <section class="box narrow">
          <h2>Ersteinrichtung</h2>
          <p>Für diese Verwaltung ist noch kein Zugang eingerichtet. Es gibt
             <b>kein</b> Standard-Passwort – das erste Konto wird hier angelegt.</p>
          <p class="vw-klein">Der Einrichtungsschlüssel steht im Serverprotokoll
             und in der Datei <code>ersteinrichtung.txt</code> im Datenverzeichnis.
             Auf dem Server lesen mit:<br>
             <code>sudo cat /var/lib/opa-peters/ersteinrichtung.txt</code></p>
          <form method="post" action="/admin/ersteinrichtung">
            <label>Einrichtungsschlüssel<input name="schluessel" required autocomplete="off"></label>
            <label>Ihr Name<input name="name" required></label>
            <label>Ihre E-Mail<input type="email" name="email" required autocomplete="username"></label>
            <label>Passwort (mindestens 12 Zeichen)
              <span class="password-wrap"><input class="password-field" type="password" name="passwort" minlength="12" required autocomplete="new-password"><button type="button" class="password-toggle">Anzeigen</button></span>
            </label>
            <label>Passwort wiederholen
              <span class="password-wrap"><input class="password-field" type="password" name="passwort2" minlength="12" required autocomplete="new-password"><button type="button" class="password-toggle">Anzeigen</button></span>
            </label>
            <button class="primary" type="submit">Erstes Konto anlegen</button>
          </form>
          <p class="vw-klein">Das Konto bekommt die Rolle Geschäftsführung.
             Danach bitte gleich den zweiten Schritt mit der Authenticator-App
             einrichten.</p>
        </section>"""
        self.send_html(page("Ersteinrichtung", body), 200)

    def handle_ersteinrichtung(self):
        """Legt das erste Konto an – einmalig und nur mit dem Schlüssel."""
        form = self.read_form()
        if sich.benutzer_anzahl() > 0:
            return self.redirect("/admin/login")
        warten = sich.gebremst("ersteinrichtung")
        if warten:
            return self.zeige_ersteinrichtung(
                error=f"Zu viele Fehlversuche. Bitte {warten} Sekunden warten."
            )
        schluessel = self.form_value(form, "schluessel").strip()
        if not einrichtungsschluessel_stimmt(schluessel):
            sich.versuch_merken("ersteinrichtung", "ersteinrichtung", False)
            sich.protokollieren("unbekannt", "sicherheit", "ersteinrichtung",
                                "Falscher Einrichtungsschlüssel", quelle="ersteinrichtung")
            return self.zeige_ersteinrichtung(error="Der Einrichtungsschlüssel stimmt nicht.")
        passwort = self.form_value(form, "passwort")
        if passwort != self.form_value(form, "passwort2"):
            return self.zeige_ersteinrichtung(error="Die beiden Passwörter sind nicht gleich.")
        if len(passwort) < 12:
            return self.zeige_ersteinrichtung(error="Das Passwort braucht mindestens 12 Zeichen.")
        try:
            sich.benutzer_anlegen(
                self.form_value(form, "email"), self.form_value(form, "name"),
                passwort, "geschaeftsfuehrung", mand.STAMM_UNTERNEHMEN,
            )
        except Exception as fehler:
            return self.zeige_ersteinrichtung(error=f"Konto nicht angelegt: {fehler}")
        sich.versuch_merken("ersteinrichtung", "ersteinrichtung", True)
        einrichtungsschluessel_verbrauchen()
        sich.protokollieren(self.form_value(form, "email"), "sicherheit",
                            self.form_value(form, "email"),
                            "Erstes Konto über die Ersteinrichtung angelegt",
                            quelle="ersteinrichtung", unternehmen_id=mand.STAMM_UNTERNEHMEN)
        return self.redirect("/admin/login?msg=" + quote_plus(
            "Konto angelegt. Bitte jetzt anmelden und den zweiten Schritt einrichten."
        ))

    def show_admin(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        search_text = (query.get("q", [""])[0] or "").strip()
        msg = (query.get("msg", [""])[0] or "").strip()
        error = (query.get("error", [""])[0] or "").strip()
        all_products = get_products(False)
        products = filter_products_by_search(all_products, search_text, include_source=True)
        source_options = "".join(f'<option value="{esc(source)}"></option>' for source in get_source_names())
        active_count = sum(1 for p in all_products if p["active"])
        inactive_count = len(all_products) - active_count
        all_orders = get_orders()
        open_orders = [order for order in all_orders if not order["completed_at"]]
        today = today_iso()
        current_entries = get_time_entries(current_month())
        today_time_entries = [entry for entry in current_entries if entry["work_date"] == today]
        locations = get_locations()
        active_locations = [location for location in locations if location_can_order(location) or location_can_time(location)]
        daily_task_count = 0
        open_production_jobs = 0
        min_stock_locations = 0
        for location in locations:
            if location.get("min_stock_enabled"):
                min_stock_locations += 1
            daily_task_count += len([task for task in normalize_cockpit_tasks(location.get("cockpit_tasks", [])) if task.get("active")])
            open_production_jobs += len([job for job in ohne_uebernommene_jobs(normalize_production_jobs(location.get("production_jobs", []))) if job.get("active")])
        backup_hint = os.path.abspath(DATA_DIR)
        admin_overview = f"""
        <section class="admin-dashboard">
            <a class="admin-dashboard-card dashboard-orders" href="/admin/orders">
                <span>Offene Bestellungen</span>
                <strong>{len(open_orders)}</strong>
                <small>{len(all_orders)} insgesamt</small>
            </a>
            <a class="admin-dashboard-card dashboard-time" href="/admin/time">
                <span>Zeiterfassung heute</span>
                <strong>{len(today_time_entries)}</strong>
                <small>{esc(format_duration(sum(entry['duration_minutes'] for entry in today_time_entries)))}</small>
            </a>
            <a class="admin-dashboard-card dashboard-cockpit" href="/admin/cockpit-content">
                <span>Aufgaben & Produktion</span>
                <strong>{daily_task_count + open_production_jobs}</strong>
                <small>{daily_task_count} Tagesaufgaben · {open_production_jobs} Produktion</small>
            </a>
            <a class="admin-dashboard-card dashboard-system" href="/admin/locations">
                <span>Aktive Standorte</span>
                <strong>{len(active_locations)}</strong>
                <small>{min_stock_locations} mit Mindestbestand</small>
            </a>
        </section>
        <details class="category-panel admin-system-note">
            <summary>System & Datensicherheit <span>Info</span></summary>
            <div class="admin-note-grid">
                <p><strong>Datenordner:</strong><br>{esc(backup_hint)}</p>
                <p><strong>Wichtig:</strong><br>Bestellungen, Arbeitszeiten, Bilder und Einstellungen sollten regelmäßig als Server-Backup gesichert werden.</p>
            </div>
        </details>
        """
        rows = []
        rows_by_category = {}
        for p in products:
            img = f'<img class="thumb" src="/uploads/{esc(p["image_filename"])}">' if p["image_filename"] else "—"
            status = "aktiv" if p["active"] else "deaktiviert"
            visibility = visible_labels(p["visible_to"])
            actions = (
                f"<div class='table-actions'>"
                f"<a class='button' href='/admin/edit-product?id={p['id']}'>Bearbeiten</a>"
                f"<form method='post' action='/admin/delete-product' data-confirm='Produkt wirklich löschen? Diese Aktion entfernt es aus dem Bestellmenü.'>"
                f"<input type='hidden' name='id' value='{p['id']}'><button class='danger'>Löschen</button></form>"
                f"</div>"
            )
            categories_label = category_text(product_categories(p))
            category_keys = " ".join(normalize_text_key(category) for category in product_categories(p))
            row_html = f"<tr class='product-row' data-category-keys='{esc(category_keys)}'><td class='select-cell'><label class='bulk-select-label'><input form='bulkProductForm' class='bulk-product-check' type='checkbox' name='selected_{p['id']}' value='1' aria-label='Produkt auswählen'><span class='bulk-checkmark'>✓</span></label> {img}</td><td>{esc(p['name'])}</td><td>{esc(categories_label)}</td><td>{esc(p['package_size'])}</td><td>{esc(p['source'])}</td><td>{esc(visibility)}</td><td>{status}</td><td>{actions}</td></tr>"
            rows.append(row_html)
            for category in product_categories(p):
                rows_by_category.setdefault(category, []).append(row_html)
        visibility_checks = "".join(
            f'<label class="visibility-option"><input type="checkbox" name="visible_{esc(location["id"])}" value="1" checked><span>{esc(location["name"])}</span></label>'
            for location in get_locations()
        )
        category_checks = category_checkboxes("category", ["Allgemein"])
        bulk_category_checks = category_checkboxes("bulk_category")
        bulk_category_select_buttons = "".join(
            f'<button class="button bulk-category-select" type="button" data-category-key="{esc(normalize_text_key(category))}">{esc(category)}</button>'
            for category in get_category_names(True)
        )
        bulk_visibility_checks = "".join(
            f'<label class="visibility-option"><input type="checkbox" name="bulk_visible_{esc(location["id"])}" value="1"><span>{esc(location["name"])}</span></label>'
            for location in get_locations()
        )
        product_table_header = "<tr><th>Auswahl / Bild</th><th>Name</th><th>Kategorie</th><th>Gebinde</th><th>Bezugsquelle</th><th>Sichtbar für</th><th>Status</th><th></th></tr>"
        def product_table(row_html):
            product_rows = "".join(row_html) if row_html else '<tr><td colspan="8">Keine passenden Produkte gefunden.</td></tr>'
            return f"<div class='table-wrap'><table>{product_table_header}{product_rows}</table></div>"
        admin_category_panels = []
        if rows:
            admin_category_panels.append(f"<details class='category-panel admin-product-panel'><summary>Alle Produkte <span>{len(rows)}</span></summary>{product_table(rows)}</details>")
            for category in sorted(rows_by_category.keys(), key=lambda item: item.lower()):
                category_rows = rows_by_category[category]
                admin_category_panels.append(f"<details class='category-panel admin-product-panel'><summary>{esc(category)} <span>{len(category_rows)}</span></summary>{product_table(category_rows)}</details>")
        body = f"""
        {admin_menu()}
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        {f'<div class="error box narrow">{esc(error)}</div>' if error else ''}
        {admin_overview}
        <section class="stats">
            <div class="stat"><strong>{active_count}</strong><span>aktive Produkte</span></div>
            <div class="stat"><strong>{inactive_count}</strong><span>deaktiviert</span></div>
        </section>
        <details class="category-panel admin-toggle-panel">
            <summary>Produkte anlegen <span>+</span></summary>
            <form method="post" action="/admin/add-product" enctype="multipart/form-data" class="two">
                <datalist id="sourceSuggestions">{source_options}</datalist>
                <p class="muted full">Kategorien legst du separat an und wählst sie hier aus.</p>
                <label>Produktname *<input name="name" required></label>
                <fieldset class="visibility-box full">
                    <legend>Kategorien *</legend>
                    <div class="visibility-grid">{category_checks}</div>
                </fieldset>
                <label>Gebindegröße *<input name="package_size" required placeholder="z. B. Karton à 12 Stück"></label>
                <label>Bezugsquelle *<input name="source" list="sourceSuggestions" required placeholder="Vorhandene wählen oder neue eintragen"></label>
                <label>Produktbild<input type="file" name="image" accept="image/*"></label>
                <fieldset class="visibility-box">
                    <legend>Sichtbar für Standorte *</legend>
                    <div class="visibility-grid">{visibility_checks}</div>
                </fieldset>
                <button class="primary" type="submit">Produkt speichern</button>
                <a class="button" href="/admin/categories">Kategorien verwalten</a>
            </form>
            <details class="category-panel bulk-add-panel">
                <summary>Mehrere Produkte gleichzeitig anlegen <span>+</span></summary>
                <form method="post" action="/admin/add-product" class="bulk-add-products">
                    <input type="hidden" id="bulkAddProductCount" name="bulk_add_count" value="3">
                    <p class="muted">Trage mehrere Produkte untereinander ein. Leere Zeilen werden automatisch übersprungen. Kategorien können mit Komma getrennt werden.</p>
                    <div id="bulkAddProductRows" class="bulk-add-product-rows">
                        <div class="bulk-add-product-row" data-bulk-add-row>
                            <label>Produktname<input name="bulk_name_0" placeholder="Produktname"></label>
                            <label>Kategorien<input name="bulk_category_0" placeholder="z. B. Getränke, Verpackung"></label>
                            <label>Gebinde<input name="bulk_package_size_0" placeholder="z. B. Karton à 12 Stück"></label>
                            <label>Bezugsquelle<input name="bulk_source_0" list="sourceSuggestions" placeholder="Vorhandene wählen oder neu eintragen"></label>
                        </div>
                        <div class="bulk-add-product-row" data-bulk-add-row>
                            <label>Produktname<input name="bulk_name_1" placeholder="Produktname"></label>
                            <label>Kategorien<input name="bulk_category_1" placeholder="z. B. Getränke, Verpackung"></label>
                            <label>Gebinde<input name="bulk_package_size_1" placeholder="z. B. Karton à 12 Stück"></label>
                            <label>Bezugsquelle<input name="bulk_source_1" list="sourceSuggestions" placeholder="Vorhandene wählen oder neu eintragen"></label>
                        </div>
                        <div class="bulk-add-product-row" data-bulk-add-row>
                            <label>Produktname<input name="bulk_name_2" placeholder="Produktname"></label>
                            <label>Kategorien<input name="bulk_category_2" placeholder="z. B. Getränke, Verpackung"></label>
                            <label>Gebinde<input name="bulk_package_size_2" placeholder="z. B. Karton à 12 Stück"></label>
                            <label>Bezugsquelle<input name="bulk_source_2" list="sourceSuggestions" placeholder="Vorhandene wählen oder neu eintragen"></label>
                        </div>
                    </div>
                    <template id="bulkAddProductTemplate">
                        <div class="bulk-add-product-row" data-bulk-add-row>
                            <label>Produktname<input name="bulk_name___INDEX__" placeholder="Produktname"></label>
                            <label>Kategorien<input name="bulk_category___INDEX__" placeholder="z. B. Getränke, Verpackung"></label>
                            <label>Gebinde<input name="bulk_package_size___INDEX__" placeholder="z. B. Karton à 12 Stück"></label>
                            <label>Bezugsquelle<input name="bulk_source___INDEX__" list="sourceSuggestions" placeholder="Vorhandene wählen oder neu eintragen"></label>
                            <button class="button bulk-add-remove" type="button">Zeile entfernen</button>
                        </div>
                    </template>
                    <div class="table-actions">
                        <button class="button" id="addBulkProductRow" type="button">Weitere Zeile hinzufügen</button>
                        <button class="primary" type="submit">Mehrere Produkte speichern</button>
                    </div>
                </form>
            </details>
        </details>
        <section class="box">
            <h2>Produkte</h2>
            <details class="category-panel admin-toggle-panel">
                <summary>Mehrere Produkte bearbeiten <span>+</span></summary>
            <form id="bulkProductForm" method="post" action="/admin/bulk-products" class="bulk-editor" data-confirm="Mehrfachbearbeitung auf ausgewählte Produkte anwenden?">
                <div class="bulk-editor-head">
                    <strong>Mehrere Produkte bearbeiten</strong>
                    <span class="muted">Produkte unten anhaken, gewünschte Felder setzen und anwenden.</span>
                </div>
                <div class="bulk-editor-grid">
                    <fieldset class="visibility-box bulk-visibility bulk-category-tools">
                        <legend>Produkte nach Kategorie auswählen</legend>
                        <label>Kategorie suchen<input id="bulkCategorySearch" type="search" placeholder="Kategorie suchen"></label>
                        <div class="bulk-category-buttons">{bulk_category_select_buttons}</div>
                        <p class="muted">Ein Klick wählt alle sichtbaren Produkte dieser Kategorie aus.</p>
                    </fieldset>
                    <label>Aktion
                        <select name="bulk_action">
                            <option value="update">Ausgewählte bearbeiten</option>
                            <option value="delete">Ausgewählte löschen</option>
                        </select>
                    </label>
                    <fieldset class="visibility-box bulk-visibility">
                        <legend>Kategorien setzen</legend>
                        <div class="visibility-grid">{bulk_category_checks}</div>
                        <p class="muted">Leer lassen = Kategorien behalten.</p>
                    </fieldset>
                    <label>Bezugsquelle
                        <input name="bulk_source" list="sourceSuggestions" placeholder="leer lassen = behalten">
                    </label>
                    <label>Status
                        <select name="bulk_active">
                            <option value="keep">Status behalten</option>
                            <option value="1">aktiv setzen</option>
                            <option value="0">deaktivieren</option>
                        </select>
                    </label>
                    <label>Sichtbarkeit
                        <select name="bulk_visibility_mode">
                            <option value="keep">Sichtbarkeit behalten</option>
                            <option value="all">für alle Standorte sichtbar</option>
                            <option value="custom">unten gewählte Standorte setzen</option>
                        </select>
                    </label>
                    <fieldset class="visibility-box bulk-visibility">
                        <legend>Standorte für Sichtbarkeit</legend>
                        <div class="visibility-grid">{bulk_visibility_checks}</div>
                    </fieldset>
                </div>
                <div class="bulk-editor-actions">
                    <label class="check"><input id="selectAllProducts" type="checkbox"> Alle sichtbaren Produkte auswählen</label>
                    <span class="bulk-selected-count" id="bulkSelectedCount">0 Produkte ausgewählt</span>
                    <button class="primary" type="submit">Auf Auswahl anwenden</button>
                </div>
            </form>
            </details>
            <form method="get" action="/admin" class="filters compact-form product-search">
                <label>Produktsuche<input name="q" value="{esc(search_text)}" placeholder="Name, Kategorie, Gebinde, Bezugsquelle oder Standort suchen"></label>
                <button type="submit">Suchen</button>
                <a class="button" href="/admin">Zurücksetzen</a>
            </form>
            <p class="muted">{len(products)} von {len(all_products)} Produkt(en) angezeigt.</p>
            <section class="category-sections">{''.join(admin_category_panels) if admin_category_panels else '<section class="box"><p>Keine passenden Produkte gefunden.</p></section>'}</section>
        </section>
        """
        self.send_html(page("Adminbereich", body, admin=True, buyer_key=self.current_buyer_key()))

    def show_admin_cockpit_content(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        msg = (query.get("msg", [""])[0] or "").strip()
        error = (query.get("error", [""])[0] or "").strip()
        selected_location = (query.get("location", [""])[0] or "").strip()
        locations = get_locations()

        def image_preview(image_filename):
            image_filename = str(image_filename or "").strip()
            if not image_filename:
                return '<span class="muted">Kein Bild hinterlegt.</span>'
            return f'<a class="cockpit-image-preview" href="/uploads/{esc(image_filename)}" target="_blank" rel="noopener"><img src="/uploads/{esc(image_filename)}" alt="">Bild öffnen</a>'

        def task_rows(prefix, tasks):
            row_items = normalize_cockpit_tasks(tasks) or [{"id": "", "title": "", "template": False, "active": True, "image_filename": ""}]
            rows_html = []
            template_cards = []
            for row_index, item in enumerate(row_items):
                image_filename = item.get("image_filename", "")
                rows_html.append(
                    f"""
                    <div class="cockpit-admin-row" data-cockpit-task-row>
                        <input type="hidden" name="{prefix}_task_id_{row_index}" value="{esc(item.get('id', ''))}">
                        <input type="hidden" name="{prefix}_task_image_current_{row_index}" value="{esc(image_filename)}">
                        <label>Aufgabe<input name="{prefix}_task_title_{row_index}" value="{esc(item.get('title', ''))}" placeholder="z. B. Kühlschrank prüfen"></label>
                        <label>Bild<input type="file" name="{prefix}_task_image_{row_index}" accept="image/*">{image_preview(image_filename)}</label>
                        <label class="check"><input id="{prefix}_task_active_{row_index}" type="checkbox" name="{prefix}_task_active_{row_index}" value="1" {"checked" if item.get('active', True) else ""}> Im Cockpit anzeigen</label>
                        <label class="check"><input type="checkbox" name="{prefix}_task_template_{row_index}" value="1" {"checked" if item.get('template') else ""}> Als Muster speichern</label>
                        <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                    </div>
                    """
                )
                if item.get("template"):
                    template_cards.append(
                        f"""
                        <div class="task-template-card">
                            <strong>{esc(item.get('title', ''))}</strong>
                            <button class="button activate-template-task" type="button" data-target="{prefix}_task_active_{row_index}">Im Cockpit anzeigen</button>
                        </div>
                        """
                    )
            template = f"""
            <template id="{prefix}_task_template">
                <div class="cockpit-admin-row" data-cockpit-task-row>
                    <input type="hidden" name="{prefix}_task_id___INDEX__" value="">
                    <input type="hidden" name="{prefix}_task_image_current___INDEX__" value="">
                    <label>Aufgabe<input name="{prefix}_task_title___INDEX__" placeholder="z. B. Kühlschrank prüfen"></label>
                    <label>Bild<input type="file" name="{prefix}_task_image___INDEX__" accept="image/*"><span class="muted">Optional</span></label>
                    <label class="check"><input id="{prefix}_task_active___INDEX__" type="checkbox" name="{prefix}_task_active___INDEX__" value="1" checked> Im Cockpit anzeigen</label>
                    <label class="check"><input type="checkbox" name="{prefix}_task_template___INDEX__" value="1"> Als Muster speichern</label>
                    <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                </div>
            </template>
            """
            template_collection = f"""
            <div class="task-template-box">
                <h3>Musteraufgaben</h3>
                <p class="muted">Gespeicherte Muster kannst du hier schnell aktivieren.</p>
                <div class="task-template-list">{''.join(template_cards) if template_cards else '<p class="muted">Noch keine Musteraufgaben gespeichert.</p>'}</div>
            </div>
            """
            return "".join(rows_html), len(row_items), template, template_collection

        def order_rows(prefix, orders):
            row_items = normalize_cockpit_orders(orders) or [{"id": "", "title": "", "note": "", "active": True, "image_filename": ""}]
            rows_html = []
            for row_index, item in enumerate(row_items):
                image_filename = item.get("image_filename", "")
                rows_html.append(
                    f"""
                    <div class="cockpit-admin-row cockpit-admin-order-row" data-cockpit-order-row>
                        <input type="hidden" name="{prefix}_order_id_{row_index}" value="{esc(item.get('id', ''))}">
                        <input type="hidden" name="{prefix}_order_image_current_{row_index}" value="{esc(image_filename)}">
                        <label>Bestellung<input name="{prefix}_order_title_{row_index}" value="{esc(item.get('title', ''))}" placeholder="z. B. Tortenbestellung Müller"></label>
                        <label>Hinweis<textarea name="{prefix}_order_note_{row_index}" rows="2" placeholder="Optional">{esc(item.get('note', ''))}</textarea></label>
                        <label>Bild<input type="file" name="{prefix}_order_image_{row_index}" accept="image/*">{image_preview(image_filename)}</label>
                        <label class="check"><input type="checkbox" name="{prefix}_order_active_{row_index}" value="1" {"checked" if item.get('active', True) else ""}> Im Cockpit anzeigen</label>
                        <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                    </div>
                    """
                )
            template = f"""
            <template id="{prefix}_order_template">
                <div class="cockpit-admin-row cockpit-admin-order-row" data-cockpit-order-row>
                    <input type="hidden" name="{prefix}_order_id___INDEX__" value="">
                    <input type="hidden" name="{prefix}_order_image_current___INDEX__" value="">
                    <label>Bestellung<input name="{prefix}_order_title___INDEX__" placeholder="z. B. Tortenbestellung Müller"></label>
                    <label>Hinweis<textarea name="{prefix}_order_note___INDEX__" rows="2" placeholder="Optional"></textarea></label>
                    <label>Bild<input type="file" name="{prefix}_order_image___INDEX__" accept="image/*"><span class="muted">Optional</span></label>
                    <label class="check"><input type="checkbox" name="{prefix}_order_active___INDEX__" value="1" checked> Im Cockpit anzeigen</label>
                    <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                </div>
            </template>
            """
            return "".join(rows_html), len(row_items), template

        def info_rows(prefix, infos):
            row_items = normalize_cockpit_infos(infos) or [{"id": "", "title": "", "text": "", "active": True, "image_filename": ""}]
            rows_html = []
            for row_index, item in enumerate(row_items):
                image_filename = item.get("image_filename", "")
                rows_html.append(
                    f"""
                    <div class="cockpit-admin-row cockpit-admin-info-row" data-cockpit-info-row>
                        <input type="hidden" name="{prefix}_info_id_{row_index}" value="{esc(item.get('id', ''))}">
                        <input type="hidden" name="{prefix}_info_image_current_{row_index}" value="{esc(image_filename)}">
                        <label>Überschrift<input name="{prefix}_info_title_{row_index}" value="{esc(item.get('title', ''))}" placeholder="z. B. Wichtig für heute"></label>
                        <label>Info<textarea name="{prefix}_info_text_{row_index}" rows="3" placeholder="Hinweis für das Cockpit">{esc(item.get('text', ''))}</textarea></label>
                        <label>Bild<input type="file" name="{prefix}_info_image_{row_index}" accept="image/*">{image_preview(image_filename)}</label>
                        <label class="check"><input type="checkbox" name="{prefix}_info_active_{row_index}" value="1" {"checked" if item.get('active', True) else ""}> Im Cockpit anzeigen</label>
                        <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                    </div>
                    """
                )
            template = f"""
            <template id="{prefix}_info_template">
                <div class="cockpit-admin-row cockpit-admin-info-row" data-cockpit-info-row>
                    <input type="hidden" name="{prefix}_info_id___INDEX__" value="">
                    <input type="hidden" name="{prefix}_info_image_current___INDEX__" value="">
                    <label>Überschrift<input name="{prefix}_info_title___INDEX__" placeholder="z. B. Wichtig für heute"></label>
                    <label>Info<textarea name="{prefix}_info_text___INDEX__" rows="3" placeholder="Hinweis für das Cockpit"></textarea></label>
                    <label>Bild<input type="file" name="{prefix}_info_image___INDEX__" accept="image/*"><span class="muted">Optional</span></label>
                    <label class="check"><input type="checkbox" name="{prefix}_info_active___INDEX__" value="1" checked> Im Cockpit anzeigen</label>
                    <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                </div>
            </template>
            """
            return "".join(rows_html), len(row_items), template

        def production_rows(prefix, jobs):
            section_options = lambda selected="": "".join(
                f'<option value="{esc(key)}" {"selected" if key == selected else ""}>{esc(label)}</option>'
                for key, label in PRODUCTION_SECTIONS.items()
            )
            row_items = normalize_production_jobs(jobs) or [{"id": "", "section": "backen", "customer_name": "", "order_text": "", "due_date": "", "note": "", "active": True, "image_filename": ""}]
            rows_html = []
            for row_index, item in enumerate(row_items):
                image_filename = item.get("image_filename", "")
                rows_html.append(
                    f"""
                    <div class="cockpit-admin-row cockpit-admin-production-row" data-cockpit-production-row>
                        <input type="hidden" name="{prefix}_production_id_{row_index}" value="{esc(item.get('id', ''))}">
                        <input type="hidden" name="{prefix}_production_image_current_{row_index}" value="{esc(image_filename)}">
                        <label>Bereich<select name="{prefix}_production_section_{row_index}">{section_options(item.get('section', 'backen'))}</select></label>
                        <label>Name<input name="{prefix}_production_customer_name_{row_index}" value="{esc(item.get('customer_name') or item.get('title', ''))}" placeholder="z. B. Müller"></label>
                        <label>Abholdatum<input type="date" name="{prefix}_production_due_date_{row_index}" value="{esc(item.get('due_date', ''))}"></label>
                        <label>Was wurde bestellt<textarea name="{prefix}_production_order_text_{row_index}" rows="2" placeholder="z. B. Eistorte Erdbeere">{esc(item.get('order_text', ''))}</textarea></label>
                        <label>Hinweis<textarea name="{prefix}_production_note_{row_index}" rows="2" placeholder="Optional">{esc(item.get('note', ''))}</textarea></label>
                        <label>Bild<input type="file" name="{prefix}_production_image_{row_index}" accept="image/*">{image_preview(image_filename)}</label>
                        <label class="check"><input type="checkbox" name="{prefix}_production_active_{row_index}" value="1" {"checked" if item.get('active', True) else ""}> Im Cockpit anzeigen</label>
                        <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                    </div>
                    """
                )
            template = f"""
            <template id="{prefix}_production_template">
                <div class="cockpit-admin-row cockpit-admin-production-row" data-cockpit-production-row>
                    <input type="hidden" name="{prefix}_production_id___INDEX__" value="">
                    <input type="hidden" name="{prefix}_production_image_current___INDEX__" value="">
                    <label>Bereich<select name="{prefix}_production_section___INDEX__">{section_options('backen')}</select></label>
                    <label>Name<input name="{prefix}_production_customer_name___INDEX__" placeholder="z. B. Müller"></label>
                    <label>Abholdatum<input type="date" name="{prefix}_production_due_date___INDEX__"></label>
                    <label>Was wurde bestellt<textarea name="{prefix}_production_order_text___INDEX__" rows="2" placeholder="z. B. Eistorte Erdbeere"></textarea></label>
                    <label>Hinweis<textarea name="{prefix}_production_note___INDEX__" rows="2" placeholder="Optional"></textarea></label>
                    <label>Bild<input type="file" name="{prefix}_production_image___INDEX__" accept="image/*"><span class="muted">Optional</span></label>
                    <label class="check"><input type="checkbox" name="{prefix}_production_active___INDEX__" value="1" checked> Im Cockpit anzeigen</label>
                    <button class="button cockpit-row-remove" type="button">Zeile entfernen</button>
                </div>
            </template>
            """
            return "".join(rows_html), len(row_items), template

        location_panels = []
        for index, location in enumerate(locations):
            prefix = f"cockpit_content_{index}"
            task_html, task_count, task_template, task_templates = task_rows(prefix, location.get("cockpit_tasks", []))
            order_html, order_count, order_template = order_rows(prefix, location.get("cockpit_orders", []))
            info_html, info_count, info_template = info_rows(prefix, location.get("cockpit_infos", []))
            production_html, production_count, production_template = production_rows(prefix, location.get("production_jobs", []))
            order_section = f"""
                    <details class="category-panel cockpit-admin-panel">
                        <summary>Bestellungen <span>{order_count}</span></summary>
                        <input type="hidden" id="{prefix}_order_count" name="{prefix}_order_count" value="{order_count}">
                        <div id="{prefix}_order_rows" class="cockpit-admin-rows" data-template-id="{prefix}_order_template" data-count-id="{prefix}_order_count">{order_html}</div>
                        {order_template}
                        <button class="button add-cockpit-row" type="button" data-target="{prefix}_order_rows">Bestellung hinzufügen</button>
                    </details>
            """
            production_section = ""
            if is_production_location(location):
                production_section = f"""
                    <details class="category-panel cockpit-admin-panel">
                        <summary>Produktionsaufgaben <span>{production_count}</span></summary>
                        <input type="hidden" id="{prefix}_production_count" name="{prefix}_production_count" value="{production_count}">
                        <div id="{prefix}_production_rows" class="cockpit-admin-rows" data-template-id="{prefix}_production_template" data-count-id="{prefix}_production_count">{production_html}</div>
                        {production_template}
                        <button class="button add-cockpit-row" type="button" data-target="{prefix}_production_rows">Produktionsaufgabe hinzufügen</button>
                    </details>
                """
            location_is_open = selected_location == location["id"]
            location_panels.append(
                f"""
                <details id="cockpit-content-{esc(location['id'])}" class="category-panel cockpit-content-location" data-location-id="{esc(location['id'])}" {"open" if location_is_open else ""}>
                    <summary>{esc(location['name'])} <span>{esc(role_label(location.get('role', 'standard')))}</span></summary>
                    <input type="hidden" name="location_id_{index}" value="{esc(location['id'])}">
                    <details class="category-panel cockpit-admin-panel">
                        <summary>Tagesaufgaben <span>{task_count}</span></summary>
                        <input type="hidden" id="{prefix}_task_count" name="{prefix}_task_count" value="{task_count}">
                        <div id="{prefix}_task_rows" class="cockpit-admin-rows" data-template-id="{prefix}_task_template" data-count-id="{prefix}_task_count">{task_html}</div>
                        {task_template}
                        <button class="button add-cockpit-row" type="button" data-target="{prefix}_task_rows">Tagesaufgabe hinzufügen</button>
                        {task_templates}
                    </details>
                    {order_section}
                    <details class="category-panel cockpit-admin-panel">
                        <summary>Info <span>{info_count}</span></summary>
                        <input type="hidden" id="{prefix}_info_count" name="{prefix}_info_count" value="{info_count}">
                        <div id="{prefix}_info_rows" class="cockpit-admin-rows" data-template-id="{prefix}_info_template" data-count-id="{prefix}_info_count">{info_html}</div>
                        {info_template}
                        <button class="button add-cockpit-row" type="button" data-target="{prefix}_info_rows">Info hinzufügen</button>
                    </details>
                    {production_section}
                </details>
                """
            )
        invoice_rows = []
        for row in cockpit_invoice_orders():
            item = row["item"]
            note = f"<br><span class='muted'>{esc(item.get('note', ''))}</span>" if item.get("note") else ""
            invoice_rows.append(
                f"""
                <tr>
                    <td>{esc(row['location']['name'])}</td>
                    <td><strong>{esc(item['title'])}</strong>{note}</td>
                    <td>{esc(row.get('updated_at') or '-')}</td>
                </tr>
                """
            )
        invoice_section = f"""
        <section class="box invoice-panel">
            <div class="section-head">
                <div><h2>Rechnungsstellung</h2><p class="muted">Cockpit-Bestellungen, die als abgeholt mit Rechnungsstellung markiert wurden.</p></div>
                <span class="pill">{len(invoice_rows)}</span>
            </div>
            <div class="table-wrap"><table><tr><th>Standort</th><th>Bestellung</th><th>Markiert am</th></tr>{''.join(invoice_rows) if invoice_rows else '<tr><td colspan="3">Aktuell keine Einträge für Rechnungsstellung.</td></tr>'}</table></div>
        </section>
        """

        body = f"""
        {admin_menu()}
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        {f'<div class="error box narrow">{esc(error)}</div>' if error else ''}
        {invoice_section}
        <section class="box">
            <div class="section-head">
                <div>
                    <h2>Aufträge & Aufgaben</h2>
                    <p class="muted">Lege Tagesaufgaben, Bestellhinweise oder Produktionsaufgaben an und ordne sie dem passenden Standort zu.</p>
                </div>
                <a class="button" href="/admin/locations">Standorte verwalten</a>
            </div>
            <form method="post" action="/admin/cockpit-content" enctype="multipart/form-data">
                <input type="hidden" name="location_count" value="{len(locations)}">
                <input type="hidden" id="cockpitContentOpenLocation" name="open_location" value="{esc(selected_location)}">
                <div class="location-list">{''.join(location_panels) if location_panels else '<p>Noch keine Standorte angelegt.</p>'}</div>
                <button class="primary" type="submit">Aufträge & Aufgaben speichern</button>
            </form>
        </section>
        """
        self.send_html(page("Aufträge & Aufgaben", body, admin=True, buyer_key=self.current_buyer_key()))


    def show_visibility(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        msg = (query.get("msg", [""])[0] or "").strip()
        error = (query.get("error", [""])[0] or "").strip()
        locations = get_locations()
        selected_location_id = (query.get("location", [""])[0] or "").strip()
        if not selected_location_id and locations:
            selected_location_id = locations[0]["id"]
        selected_location = find_location(selected_location_id)
        products = get_products(False, sort="category")
        categories = sorted({category for p in products for category in product_categories(p)}, key=lambda item: item.lower())
        location_options = "".join(
            f'<option value="{esc(location["id"])}" {"selected" if location["id"] == selected_location_id else ""}>{esc(location["name"])}</option>'
            for location in locations
        )
        visible_product_ids = {
            str(product["id"]) for product in products
            if selected_location_id in product_visible_location_keys(product["visible_to"])
        }
        category_checks = []
        for category in categories:
            category_products = [p for p in products if product_has_category(p, category)]
            all_visible = bool(category_products) and all(str(p["id"]) in visible_product_ids for p in category_products)
            category_checks.append(
                f'<label class="visibility-option"><input class="visibility-category-toggle" type="checkbox" name="category_{esc(category)}" value="1" data-category="{esc(category)}" {"checked" if all_visible else ""}><span>{esc(category)} ({len(category_products)})</span></label>'
            )
        product_panels = []
        for category in categories:
            category_products = [p for p in products if product_has_category(p, category)]
            product_checks = "".join(
                f'<label class="visibility-option product-visibility-option" data-suche="{esc(" ".join([product["name"] or "", product["package_size"] or "", category, product["source"] or ""]))}"><input class="visibility-product-check" type="checkbox" name="product_{product["id"]}" value="1" data-category="{esc(category)}" {"checked" if str(product["id"]) in visible_product_ids else ""}><span>{esc(product["name"])}<small>{esc(product["package_size"])}</small></span></label>'
                for product in category_products
            )
            product_panels.append(
                f"<details class='category-panel admin-product-panel'><summary>{esc(category)} <span>{len(category_products)}</span></summary><div class='visibility-grid product-visibility-grid'>{product_checks}</div></details>"
            )
        body = f"""
        {admin_menu()}
        {f'<div class="success box narrow">{esc(msg)}</div>' if msg else ''}
        {f'<div class="error box narrow">{esc(error)}</div>' if error else ''}
        <section class="box">
            <div class="section-head">
                <div>
                    <h2>Sichtbarkeit je Standort</h2>
                    <p class="muted">Lege fest, welche Produktkategorien oder Einzelprodukte ein Standort im Bestellbereich sehen darf.</p>
                </div>
                <a class="button" href="/admin/locations">Standorte bearbeiten</a>
            </div>
            <form method="get" action="/admin/visibility" class="filters compact-form">
                <label>Standort auswählen<select name="location">{location_options}</select></label>
                <button class="primary" type="submit">Anzeigen</button>
            </form>
        </section>
        <section class="box">
            <h2>{esc(selected_location["name"] if selected_location else "Kein Standort")}</h2>
            <form method="post" action="/admin/visibility" data-confirm="Sichtbarkeit für diesen Standort speichern?">
                <input type="hidden" name="location_id" value="{esc(selected_location_id)}">
                <fieldset class="visibility-box">
                    <legend>Kategorien schnell auswählen</legend>
                    <div class="visibility-grid">{''.join(category_checks) if category_checks else '<p>Keine Kategorien vorhanden.</p>'}</div>
                    <p class="muted">Eine Kategorie setzt die darunterliegenden Produkte. Einzelprodukte kannst du danach zusätzlich an- oder abwählen.</p>
                </fieldset>
                <div class="category-sections">{''.join(product_panels) if product_panels else '<p>Keine Produkte vorhanden.</p>'}</div>
                <button class="primary visibility-save" type="submit">Sichtbarkeit speichern</button>
            </form>
        </section>
        """
        self.send_html(page("Sichtbarkeit", body, admin=True, buyer_key=self.current_buyer_key()))


    # =================================================================
    #   VERWALTUNG NEU – Übersicht, Mehr, Sortiment
    # =================================================================

    def query_text(self, query, key):
        return ((query or {}).get(key, [""])[0] or "").strip()

    def admin_seite(self, titel, body, status=200):
        self.send_html(page(titel, body, admin=True, buyer_key=self.current_buyer_key()), status)

    def show_admin_overview(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        # Alte Links mit Produktsuche (/admin?q=…) landen auf der Produktseite
        if self.query_text(query, "q"):
            return self.redirect("/admin/products?q=" + quote_plus(self.query_text(query, "q")))
        heute = berlin_now()
        filter_id = getattr(_ANFRAGE, "standort_filter", "")
        filter_ort = find_location(filter_id) if filter_id else None
        offene = offene_bestellungen()
        if filter_ort:
            offene = [o for o in offene if o["location"] in (filter_ort["name"], filter_ort["id"])]
        bestell_zeilen = []
        for order in offene[:6]:
            anzahl = len(get_order_items(order["id"]))
            notiz = f'<small class="vw-notiz">„{esc(order["note"])}“</small>' if order["note"] else ""
            bestell_zeilen.append(
                f'<a class="vw-zeile" href="/admin/orders#bestellung-{order["id"]}">'
                f'<span><b>{esc(order["location"])}</b><small>{esc(freundliches_datum(order["created_at"]))} · {anzahl} Positionen · {esc(order["ordered_by"] or "")}</small>{notiz}</span>'
                f'<span class="vw-pfeil" aria-hidden="true">›</span></a>'
            )
        mehr_bestellungen = f'<p class="vw-klein">… und {len(offene) - 6} weitere</p>' if len(offene) > 6 else ""
        bestell_karte = f"""
        <section class="vw-karte">
            <div class="vw-karte-kopf"><h3>Neue Bestellungen</h3><span class="vw-zahl {'rot' if offene else ''}">{len(offene)}</span></div>
            <div class="vw-liste">{''.join(bestell_zeilen) if bestell_zeilen else '<p class="vw-leer">Keine offenen Bestellungen. 👍</p>'}</div>
            {mehr_bestellungen}
            <div class="vw-karte-fuss">
                <a class="button primary" href="/admin/einkauf">Einkaufsliste nach Händler</a>
                <a class="button" href="/admin/orders">Alle offenen</a>
            </div>
        </section>"""

        threads = cockpit_message_threads(filter_id) if filter_ort else cockpit_message_threads()
        ungelesen = [t for t in threads if t["unread_admin"]]
        nachricht_zeilen = []
        for thread in (ungelesen or threads)[:5]:
            vorschau = (thread.get("last_message") or "")[:80]
            punkt = f'<i class="vw-punkt">{thread["unread_admin"]}</i>' if thread["unread_admin"] else ""
            link = f'/admin/messages?location={quote_plus(thread["location_id"])}&recipient={quote_plus(thread["recipient_name"])}'
            nachricht_zeilen.append(
                f'<a class="vw-zeile" href="{link}">'
                f'<span><b>{esc(thread["recipient_name"])} · {esc(thread["location_name"])}</b><small>{esc(vorschau)}</small></span>'
                f'<span class="vw-zeit">{esc(freundliches_datum(thread["last_created_at"]))}{punkt}</span></a>'
            )
        nachrichten_karte = f"""
        <section class="vw-karte">
            <div class="vw-karte-kopf"><h3>{'Ungelesene Nachrichten' if ungelesen else 'Nachrichten'}</h3><span class="vw-zahl {'rot' if ungelesen else ''}">{sum(t['unread_admin'] for t in threads)}</span></div>
            <div class="vw-liste">{''.join(nachricht_zeilen) if nachricht_zeilen else '<p class="vw-leer">Noch keine Nachrichten.</p>'}</div>
            <div class="vw-karte-fuss"><a class="button" href="/admin/messages">Alle Nachrichten</a></div>
        </section>"""

        heute_iso = today_iso()
        heute_eintraege = [e for e in get_time_entries(current_month()) if e["work_date"] == heute_iso
                           and (not filter_ort or e["work_location"] == filter_ort["name"])]
        dienst_zeilen = "".join(
            f'<div class="vw-zeile"><span><b>{esc(e["employee_name"])}</b><small>{esc(e["work_location"])}</small></span>'
            f'<span class="vw-zeit">{esc(e["start_time"])}–{esc(e["end_time"])}</span></div>'
            for e in sorted(heute_eintraege, key=lambda e: e["start_time"] or "")
        )
        aufgaben_zeilen = []
        aufgaben_offen = 0
        for location in get_locations():
            if filter_ort and location["id"] != filter_id:
                continue
            tasks = [t for t in normalize_cockpit_tasks(location.get("cockpit_tasks", [])) if t.get("active")]
            if not tasks:
                continue
            states = get_cockpit_state_details(location["id"])
            erledigt = sum(
                1 for t in tasks
                if states.get(("task", t["id"]), {}).get("state") == "done" and cockpit_state_is_from_today(states.get(("task", t["id"])))
            )
            aufgaben_offen += len(tasks) - erledigt
            prozent = round(100 * erledigt / len(tasks))
            aufgaben_zeilen.append(
                f'<a class="vw-zeile" href="/admin/aufgaben?standort={quote_plus(location["id"])}"><span><b>{esc(location["name"])}</b>'
                f'<small>Tagesaufgaben: {erledigt} von {len(tasks)} erledigt</small><span class="vw-balken"><span style="width:{prozent}%"></span></span></span></a>'
            )
        dienst_karte = f"""
        <section class="vw-karte">
            <div class="vw-karte-kopf"><h3>Heute im Dienst</h3><span class="vw-zahl">{len(heute_eintraege)}</span></div>
            <div class="vw-liste">{dienst_zeilen or '<p class="vw-leer">Heute hat noch niemand Zeiten eingetragen.</p>'}</div>
            {f'<h4 class="vw-zwischentitel">Aufgaben heute</h4><div class="vw-liste">{"".join(aufgaben_zeilen)}</div>' if aufgaben_zeilen else ''}
            <div class="vw-karte-fuss"><a class="button primary" href="/admin/time">Zeiten</a><a class="button" href="/admin/aufgaben">Aufgaben</a></div>
        </section>"""

        hinweise = list(admin_hinweise())
        hinweis_html = ""
        produkte = get_products(False)
        try:
            neue_kunden = kb.kennzahlen()["offen"]
        except Exception:
            neue_kunden = 0

        def kennzahl(zahl, text, link, dringend=False, gefiltert=True):
            klasse = "dringend" if (dringend and zahl) else ("ruhig" if not zahl else "")
            alle = '<small class="kz-alle">alle Standorte</small>' if (filter_ort and not gefiltert) else ""
            return f'<a class="kennzahl {klasse}" href="{link}"><b>{zahl}</b><span>{esc(text)}</span>{alle}</a>'
        # Dringendes zuerst: nur tatsächliche Zahlen, nur was das Konto sehen darf; jede Karte führt direkt zur Bearbeitung
        try:
            prod_k = prod.kennzahlen() if self.darf("produktion.verwalten") else {}
        except Exception:
            prod_k = {}
        try:
            zeit_k = lvb.dashboard_zahlen() if self.darf(vap11.R_ZEITEN) else {}
        except Exception:
            zeit_k = {}
        karten = []
        if self.darf("kundenauftraege.verwalten"):
            karten.append(kennzahl(neue_kunden, "neue Kundenaufträge", "/admin/kundenbestellungen", True, False))
        if zeit_k:
            karten.append(kennzahl(zeit_k.get("offene_freigaben", 0), "zu bestätigende Arbeitszeiten", "/admin/personal/freigaben", True, False))
        karten.append(kennzahl(len(offene), "offene interne Bestellungen", "/admin/orders", True, True))
        if prod_k:
            karten.append(kennzahl(prod_k.get("ueberfaellig", 0), "überfällige Produktionsaufträge", "/admin/produktion?status=ueberfaellig", True, False))
        filter_hinweis = ""
        if filter_ort:
            filter_hinweis = (f'<p class="vw-filterhinweis">Standortfilter <b>{esc(filter_ort["name"])}</b>: gilt für interne Bestellungen, Nachrichten, '
                              'Dienstzeiten und Tagesaufgaben. Karten mit „alle Standorte“ zeigen immer das ganze Unternehmen.</p>')
        kennzahlen_html = ('<section class="kennzahlen-block" aria-label="Jetzt zu erledigen"><h3 class="vw-abschnitt">Jetzt zu erledigen</h3>'
                           '<div class="kennzahlen">' + "".join(karten) + "</div></section>" + filter_hinweis)
        if prod_k:
            for text, n, link in (("Terminkonflikte durch geänderte Aufträge", prod_k.get("konflikte", 0), "/admin/produktion?status=konflikt"),
                                  ("Fehlgeschlagene Aktualisierungen der Produktionsplanung", prod_k.get("fehler", 0), "/admin/produktion?fehler=1")):
                if n:
                    hinweise.append((f"{n} {text}", link, "Ansehen"))
        if hinweise:
            hinweis_html = '<section class="vw-hinweise"><h3>Hinweise</h3>' + "".join(
                f'<div class="vw-hinweis"><span>{esc(text)}</span><a class="button" href="{esc(link)}">{esc(label)}</a></div>'
                for text, link, label in hinweise
            ) + "</section>"
        # Heute: Abholungen, Rückgaben, Produktion – nur wenn das Konto die Produktion sehen darf
        heute_karte = ""
        if prod_k:
            zeilen_h = [("Kundenabholungen heute", prod_k.get("abholungen_heute", 0), "/admin/kalender?ansicht=tag&typ=abholung"),
                        ("Mietgeräterückgaben heute", prod_k.get("rueckgaben_heute", 0), "/admin/kalender?ansicht=tag&typ=rueckgabe"),
                        ("Produktion heute", prod_k.get("heute", 0), "/admin/produktion?zeitraum=heute&typ=herstellung"),
                        ("Dekorationen heute", prod_k.get("dekoration_heute", 0), "/admin/produktion?zeitraum=heute&typ=dekoration"),
                        ("Anstehende Produktionsaufgaben", prod_k.get("offen", 0), "/admin/produktion")]
            li = "".join(f'<a class="vw-zeile" href="{z}"><span><b>{n}</b> {esc(t)}</span><span class="vw-pfeil" aria-hidden="true">›</span></a>' for t, n, z in zeilen_h)
            alle_hinweis = '<p class="vw-klein">Alle Standorte</p>' if filter_ort else ""
            heute_karte = (f'<section class="vw-karte"><div class="vw-karte-kopf"><h3>Heute</h3></div><div class="vw-liste">{li}</div>{alle_hinweis}'
                           '<div class="vw-karte-fuss"><a class="button primary" href="/admin/kalender?ansicht=tag">Tageskalender</a></div></section>')
        auftragshinweise_html = vau.auftragshinweise() if self.darf("kundenauftraege.verwalten") else ""
        weitere = vpr.karte_dashboard(self) + vap.karte_dashboard(self) + vap11.karte_dashboard(self)
        weitere_html = f'<details class="vw-weitere"><summary>Weitere Aufgaben und Kennzahlen (Aufträge, Produktion, Kalkulation, Rechnungen, Personal)</summary><div class="vw-raster-3">{weitere}</div></details>' if weitere else ""
        filter_text = f" · Standort {filter_ort['name']}" if filter_ort else ""
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {ap02_warnungen()}
        {admin_kopf('Übersicht', f'{WOCHENTAGE_KURZ[heute.weekday()]}, {heute.strftime("%d.%m.%Y")}{esc(filter_text)}')}
        {kennzahlen_html}
        {auftragshinweise_html}
        {hinweis_html}
        <h3 class="vw-abschnitt">Heute und demnächst</h3>
        <div class="vw-raster-3">{heute_karte}{kb.karte_uebersicht()}{dienst_karte}</div>
        <h3 class="vw-abschnitt">Bestellungen und Nachrichten</h3>
        <div class="vw-raster-3">{bestell_karte}{nachrichten_karte}</div>
        {weitere_html}
        """
        self.admin_seite("Verwaltung", kb.STIL + body)

    def show_admin_more(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        body = admin_kopf("Mehr", "Alle Bereiche der Zentrale") + nav8.mehr_html(nav_erlaubt, admin_zaehler(), symbol) + \
            '<p class="bereich-abmelden"><a class="button" href="/admin/logout">Abmelden</a></p>'
        self.admin_seite("Mehr", body)

    def show_admin_bereich(self, query=None):
        """Übersicht eines Hauptbereichs mit allen Unterfunktionen (nur, was das Konto öffnen darf)."""
        if not self.is_admin():
            return self.redirect("/admin/login")
        ergebnis = nav8.bereichsseite_html(self.query_text(query or {}, "b"), nav_erlaubt, admin_zaehler(), symbol)
        if not ergebnis:
            return self.redirect("/admin/mehr")
        titel, inhalt = ergebnis
        self.admin_seite(titel, admin_kopf(titel) + inhalt)

    # ---------------------------------------------------------- Produkte
    def show_products(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        produkte = get_products(False, sort="category")
        gruppen = visible_category_names()
        haendler = get_source_names()
        standorte = get_locations()
        alle_standorte = set(location_ids())
        zaehler = {}
        zeilen = []
        _cb = db()
        _such_bezug = such.bezugsinfo(_cb, unternehmen_jetzt())
        _cb.close()
        for p in produkte:
            kategorien = product_categories(p)
            for k in kategorien:
                zaehler[k] = zaehler.get(k, 0) + 1
            sichtbar = set(product_visible_location_keys(p["visible_to"]))
            if sichtbar >= alle_standorte:
                sichtbar_text = "alle Standorte"
            elif not sichtbar:
                sichtbar_text = "kein Standort"
            else:
                sichtbar_text = ", ".join(l["name"] for l in standorte if l["id"] in sichtbar)
            bild = (
                f'<span>{esc((p["name"] or "?")[:1].upper())}</span><img src="/uploads/{esc(p["image_filename"])}" alt="" loading="lazy" onerror="this.remove()">'
                if p["image_filename"] else f'<span>{esc((p["name"] or "?")[:1].upper())}</span>'
            )
            basis_preis, basis_einheit = produkt_basispreis(p)
            preis_text = (f'<span class="vw-produkt-preis">{geld(basis_preis)}/{BASIS_NAME.get(basis_einheit, basis_einheit or "?")}</span>'
                          if basis_preis is not None else '<span class="vw-produkt-preis vw-grau">kein Preis</span>')
            suche = " ".join([p["name"] or "", p["package_size"] or "", p["source"] or "",
                              " ".join(kategorien), (p["artikelnummer"] if "artikelnummer" in p.keys() else "") or "",
                              " ".join(_such_bezug.get(p["id"], ([], []))[0] + _such_bezug.get(p["id"], ([], []))[1])])   # Lieferanten und Lieferantennummern
            status = "" if p["active"] else '<span class="vw-marke grau">ausgeblendet</span>'
            zeilen.append(f"""
            <div class="vw-produkt {'ist-aus' if not p['active'] else ''}" id="p-{p['id']}" data-id="{p['id']}" data-suche="{esc(suche)}"
                 data-gruppen="{esc(' '.join(normalize_text_key(k) for k in kategorien))}" data-haendler="{esc(normalize_text_key(p['source']))}" data-status="{'aktiv' if p['active'] else 'aus'}">
                <label class="vw-auswahl"><input class="vw-produkt-check" type="checkbox" form="bulkProductForm" name="selected_{p['id']}" value="1" aria-label="{esc(p['name'])} auswählen"></label>
                <button type="button" class="vw-produkt-knopf" data-produkt="{p['id']}">
                    <span class="vw-bild">{bild}</span>
                    <span class="vw-produkt-text"><b>{esc(p['name'])}</b><small>{esc(p['package_size'])} · {esc(category_text(kategorien))}</small></span>
                    <span class="vw-produkt-haendler">{esc(p['source'])}</span>
                    {preis_text}
                    <span class="vw-produkt-sicht">{esc(sichtbar_text)}</span>
                    <span class="vw-produkt-status">{status}</span>
                </button>
            </div>""")
        chips = '<button type="button" class="vw-chip" data-gruppe="" aria-pressed="true">Alle <span>' + str(len(produkte)) + "</span></button>" + "".join(
            f'<button type="button" class="vw-chip" data-gruppe="{esc(normalize_text_key(g))}" aria-pressed="false">{esc(g)} <span>{zaehler.get(g, 0)}</span></button>'
            for g in gruppen if zaehler.get(g)
        )
        haendler_optionen = '<option value="">Alle Händler</option>' + "".join(
            f'<option value="{esc(normalize_text_key(h))}">{esc(h)}</option>' for h in haendler
        )
        quelle_liste = "".join(f'<option value="{esc(h)}"></option>' for h in haendler)
        sichtbar_hidden = "".join(f'<input type="hidden" name="visible_{esc(l["id"])}" value="1">' for l in standorte)
        bulk_sicht = "".join(
            f'<label class="vw-schalter"><input type="checkbox" name="bulk_visible_{esc(l["id"])}" value="1"><span>{esc(l["name"])}</span></label>'
            for l in standorte
        )
        aus = sum(1 for p in produkte if not p["active"])
        aktionen = (
            '<button type="button" class="primary" data-dialog="neuesProdukt">+ Neues Produkt</button>'
            '<a class="button" href="/admin/import">Aus Datei importieren</a>'
        )
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Sortiment', f'{len(produkte)} Produkte' + (f' · {aus} ausgeblendet' if aus else ''), aktionen, SORTIMENT_REITER, 'produkte')}
        <datalist id="sourceSuggestions">{quelle_liste}</datalist>
        <datalist id="vwGruppenListe">{''.join(f'<option value="{esc(g)}"></option>' for g in gruppen)}</datalist>
        <section class="vw-werkzeug">
            <label class="vw-suche"><span class="sr-only">Suchen</span><input id="vwProduktSuche" type="search" value="{esc(self.query_text(query, 'q'))}" placeholder="Produkt, Gebinde oder Händler suchen …" autocomplete="off"></label>
            <select id="vwHaendlerFilter" aria-label="Händler">{haendler_optionen}</select>
            <select id="vwStatusFilter" aria-label="Status"><option value="">Alle</option><option value="aktiv">nur sichtbare</option><option value="aus">nur ausgeblendete</option></select>
        </section>
        <div class="vw-chips" id="vwGruppenChips">{chips}</div>
        <div class="vw-produkt-kopf"><label class="vw-auswahl"><input type="checkbox" id="vwAlleWaehlen" aria-label="Alle angezeigten auswählen"></label><span>Produkt</span><span>Händler</span><span>Sichtbar für</span><span></span></div>
        <div class="vw-produktliste" id="vwProduktliste">{''.join(zeilen) or '<p class="vw-leer">Noch keine Produkte angelegt.</p>'}</div>
        <p class="vw-leer" id="vwKeinTreffer" hidden>Kein Produkt passt zur Suche.</p>

        <form id="bulkProductForm" method="post" action="/admin/bulk-products">
            <div class="vw-massenleiste" id="vwMassenleiste" hidden>
                <span id="vwAuswahlZahl">0 ausgewählt</span>
                <button type="button" class="vw-hell" data-dialog="massenBearbeiten">Bearbeiten …</button>
                <button type="submit" class="vw-gefahr-hell" name="bulk_action" value="delete" data-vw-confirm="Ausgewählte Produkte wirklich löschen? Bereits gespeicherte Bestellungen behalten ihre Daten.">Löschen</button>
                <button type="button" class="vw-leise" id="vwAuswahlAufheben">Auswahl aufheben</button>
            </div>
            <dialog class="vw-dialog" id="massenBearbeiten">
                <div class="vw-dialog-kopf"><h3>Ausgewählte Produkte ändern</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
                <p class="vw-klein">Nur was du hier ausfüllst, wird geändert. Leere Felder bleiben wie sie sind.</p>
                <fieldset class="vw-feldgruppe"><legend>Warengruppe setzen</legend><div class="vw-schalter-raster">{category_checkboxes('bulk_category')}</div></fieldset>
                <label>Händler<input name="bulk_source" list="sourceSuggestions" placeholder="leer lassen = behalten"></label>
                <label>Sichtbarkeit im Bestellbereich<select name="bulk_active"><option value="keep">so lassen</option><option value="1">sichtbar</option><option value="0">ausblenden</option></select></label>
                <label>Für welche Standorte<select name="bulk_visibility_mode" id="vwMassenSicht"><option value="keep">so lassen</option><option value="all">für alle Standorte</option><option value="custom">nur für diese:</option></select></label>
                <div class="vw-schalter-raster" id="vwMassenStandorte" hidden>{bulk_sicht}</div>
                <div class="vw-dialog-fuss"><button type="submit" class="primary" name="bulk_action" value="update">Änderungen anwenden</button></div>
            </dialog>
        </form>

        <dialog class="vw-dialog vw-seitenfenster" id="vwProduktPanel" aria-label="Produkt bearbeiten">
            <div id="vwProduktPanelInhalt"><p class="vw-leer">Wird geladen …</p></div>
        </dialog>

        <dialog class="vw-dialog vw-seitenfenster" id="neuesProdukt">
            <div class="vw-dialog-kopf"><h3>Neues Produkt</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/add-product" enctype="multipart/form-data" class="vw-formular">
                {sichtbar_hidden}
                <label>Produktname *<input name="name" required></label>
                <div class="vw-zwei">
                    <label>Gebinde *<input name="package_size" required placeholder="z. B. Karton à 12 Stück"></label>
                    <label>Händler *<input name="source" list="sourceSuggestions" required placeholder="aus der Liste wählen"></label>
                </div>
                <fieldset class="vw-feldgruppe"><legend>Warengruppe *</legend><div class="vw-schalter-raster">{category_checkboxes('category')}</div></fieldset>
                <div class="vw-zwei">
                    {'<label>Einkaufspreis je Gebinde (€)<input name="einkaufspreis" inputmode="decimal" placeholder="optional"></label>' if self.darf("einkaufspreise.sehen") else ''}
                    <label>Inhalt je Gebinde<input name="inhalt_menge" inputmode="decimal" placeholder="z. B. 5"></label>
                </div>
                <label>Einheit des Inhalts{einheit_auswahl('inhalt_einheit', 'kg')}</label>
                <label>Bild (optional)<input type="file" name="image" accept="image/*"></label>
                <p class="vw-klein">Neue Produkte sind für alle Standorte sichtbar. Einschränken kannst du das beim jeweiligen Standort unter „Sortiment“.</p>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Produkt speichern</button></div>
            </form>
            <details class="vw-aufklapp">
                <summary>Mehrere Produkte auf einmal anlegen</summary>
                <form method="post" action="/admin/add-product" class="vw-formular">
                    <input type="hidden" id="bulkAddProductCount" name="bulk_add_count" value="3">
                    <p class="vw-klein">Eine Zeile pro Produkt. Leere Zeilen werden übersprungen.</p>
                    <div id="bulkAddProductRows" class="vw-mehrfach">
                        {''.join(self._bulk_add_row(i) for i in range(3))}
                    </div>
                    <template id="bulkAddProductTemplate">{self._bulk_add_row('__INDEX__', entfernen=True)}</template>
                    <div class="vw-dialog-fuss"><button class="button" id="addBulkProductRow" type="button">+ Zeile</button><button class="primary" type="submit">Alle speichern</button></div>
                </form>
            </details>
        </dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Sortiment", body)

    def _bulk_add_row(self, index, entfernen=False):
        knopf = '<button class="vw-leise bulk-add-remove" type="button" aria-label="Zeile entfernen">×</button>' if entfernen else ""
        return (
            f'<div class="vw-mehrfach-zeile" data-bulk-add-row>'
            f'<input name="bulk_name_{index}" placeholder="Produktname" aria-label="Produktname">'
            f'<input name="bulk_package_size_{index}" placeholder="Gebinde" aria-label="Gebinde">'
            f'<input name="bulk_source_{index}" list="sourceSuggestions" placeholder="Händler" aria-label="Händler">'
            f'<input name="bulk_category_{index}" placeholder="Warengruppe" list="vwGruppenListe" aria-label="Warengruppe">'
            f'{knopf}</div>'
        )

    def product_edit_form(self, product):
        """Bearbeiten-Formular – im Seitenfenster und als eigene Seite."""
        sichtbar = set(product_visible_location_keys(product["visible_to"]))
        sichtbar_namen = [l["name"] for l in get_locations() if l["id"] in sichtbar]
        sichtbar_hidden = "".join(
            f'<input type="hidden" name="visible_{esc(l["id"])}" value="1">' for l in get_locations() if l["id"] in sichtbar
        )
        if not sichtbar_namen:
            sichtbar_text = "für keinen Standort"
        elif len(sichtbar_namen) == len(get_locations()):
            sichtbar_text = "für alle Standorte"
        else:
            sichtbar_text = "nur für " + ", ".join(sichtbar_namen)
        bild = (
            f'<img class="vw-vorschau" src="/uploads/{esc(product["image_filename"])}" alt="">'
            if product["image_filename"] else '<p class="vw-klein">Noch kein Bild hinterlegt.</p>'
        )
        quelle_liste = "".join(f'<option value="{esc(h)}"></option>' for h in get_source_names())
        zeilen_haendler = haendler_zeilen(product["id"])
        eigene = next((z for z in zeilen_haendler if (z["haendler"] or "").strip().lower() == (product["source"] or "").strip().lower()), None)
        eigener_preis = eigene["einkaufspreis"] if eigene else None
        if len(zeilen_haendler) > 1:
            reihen = []
            for z in zeilen_haendler:
                je_wert, je_basis = zeile_je_basis(z)
                nummer = f'<small class="vw-klein-block">Nr. {esc(z["artikelnummer"])}</small>' if z["artikelnummer"] else ""
                je_text = f'{geld(je_wert)}/{BASIS_NAME.get(je_basis, "?")}' if je_wert is not None else "–"
                reihen.append(
                    f'<tr><td>{esc(z["haendler"])}{nummer}</td>'
                    f'<td class="zahl">{geld(z["einkaufspreis"]) if z["einkaufspreis"] is not None else "–"}</td>'
                    f'<td class="zahl">{je_text}</td></tr>')
            haendler_tabelle = ('<div class="vw-tabelle-wrap"><table class="vw-tabelle"><thead><tr><th>Händler</th>'
                                '<th class="zahl">je Gebinde</th><th class="zahl">je Einheit</th></tr></thead>'
                                f'<tbody>{"".join(reihen)}</tbody></table></div>'
                                '<p class="vw-klein">Gerechnet wird mit dem günstigsten dieser Preise.</p>')
        else:
            haendler_tabelle = ""
        basis_preis, basis = produkt_basispreis(product)
        preis_hinweis = (f"Daraus rechnet das System <b>{geld(basis_preis)} je {BASIS_NAME.get(basis, basis)}</b>"
                         + (f" · Preisstand {esc(product['preis_stand'])}" if product['preis_stand'] else "")
                         + ". Dieser Preis gilt für Kalkulation und Inventur."
                         if basis_preis is not None
                         else "Trag Preis und Inhalt ein, dann rechnet das System den Preis je kg, Liter oder Stück – für Kalkulation und Inventur.")
        if self.darf("einkaufspreise.sehen"):
            einkauf_block = f"""<fieldset class="vw-feldgruppe"><legend>Einkauf</legend>
                <p class="vw-klein">Hausnummer <b>{esc(product['artikelnummer'] or '–')}</b> · wird vom System vergeben und ändert sich nie.</p>
                <label>Einkaufspreis je Gebinde bei {esc(product['source'])} (€)<input name="einkaufspreis" inputmode="decimal" value="{zahl_kurz(eigener_preis) if eigener_preis is not None else ''}" placeholder="z. B. 14,05"></label>
                <div class="vw-zwei">
                    <label>Inhalt je Gebinde<input name="inhalt_menge" inputmode="decimal" value="{zahl_kurz(product['inhalt_menge']) if product['inhalt_menge'] else ''}" placeholder="z. B. 5"></label>
                    <label>Einheit{einheit_auswahl('inhalt_einheit', product['inhalt_einheit'] or 'kg')}</label>
                </div>
                <p class="vw-klein">{preis_hinweis}</p>
                {haendler_tabelle}
            </fieldset>
            <p class="vw-klein"><a href="/admin/artikel/detail?id={product['id']}">Lieferanten, Gebindegrößen und Preisverlauf ansehen</a></p>"""
        else:
            einkauf_block = f"""<fieldset class="vw-feldgruppe"><legend>Einkauf</legend>
                <p class="vw-klein">Hausnummer <b>{esc(product['artikelnummer'] or '–')}</b>. Einkaufspreise sind nur für Benutzer mit dem Recht „Einkaufspreise sehen“ sichtbar.</p></fieldset>"""
        return f"""
        <div class="vw-dialog-kopf"><h3>{esc(product['name'])}</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
        <form method="post" action="/admin/update-product" enctype="multipart/form-data" class="vw-formular">
            <datalist id="sourceSuggestionsPanel">{quelle_liste}</datalist>
            <input type="hidden" name="id" value="{esc(product['id'])}">
            {sichtbar_hidden}
            <label>Produktname *<input name="name" required value="{esc(product['name'])}"></label>
            <div class="vw-zwei">
                <label>Gebinde *<input name="package_size" required value="{esc(product['package_size'])}"></label>
                <label>Händler *<input name="source" list="sourceSuggestionsPanel" required value="{esc(product['source'])}"></label>
            </div>
            <fieldset class="vw-feldgruppe"><legend>Warengruppe *</legend><div class="vw-schalter-raster">{category_checkboxes('category', product_categories(product))}</div></fieldset>
            {einkauf_block}
            <label>Im Bestellbereich<select name="active"><option value="1" {"selected" if product["active"] else ""}>sichtbar</option><option value="0" {"selected" if not product["active"] else ""}>ausgeblendet</option></select></label>
            <div class="vw-zwei vw-bildfeld"><div>{bild}</div><label>Neues Bild<input type="file" name="image" accept="image/*"></label></div>
            <p class="vw-klein">Sichtbar {esc(sichtbar_text)}. Ändern kannst du das beim jeweiligen <a href="/admin/locations">Standort</a> unter „Sortiment“.</p>
            <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div>
        </form>
        <form method="post" action="/admin/delete-product" class="vw-gefahrzone" data-vw-confirm="„{esc(product['name'])}“ wirklich löschen? Es verschwindet aus dem Bestellbereich. Alte Bestellungen behalten ihre Daten.">
            <input type="hidden" name="id" value="{esc(product['id'])}">
            <span>Produkt endgültig entfernen</span>
            <button class="danger" type="submit">Löschen</button>
        </form>
        """

    def show_edit_product(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        product = get_product(self.query_text(query, "id"))
        if not product:
            if self.query_text(query, "embed"):
                return self.send_html(b'<p class="vw-leer">Produkt wurde nicht gefunden.</p>', 404)
            return self.redirect("/admin/products?error=" + quote_plus("Produkt wurde nicht gefunden."))
        formular = self.product_edit_form(product)
        if self.query_text(query, "embed"):
            return self.send_html(formular.encode("utf-8"))
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Sortiment', '', '<a class="button" href="/admin/products">‹ Zurück zur Liste</a>', SORTIMENT_REITER, 'produkte')}
        <section class="vw-karte vw-schmal">{formular}</section>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Produkt bearbeiten", body)

    # ---------------------------------------------------------- Warengruppen
    def show_categories(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        produkte = get_products(False)
        zeilen = []
        for name in get_category_names(True):
            anzahl = sum(1 for p in produkte if product_has_category(p, name))
            if name == "Allgemein" and not anzahl:
                continue
            if anzahl:
                loeschen = f'<span class="vw-klein">Löschen geht erst, wenn keine Produkte mehr drin sind.</span>'
            else:
                loeschen = (
                    f'<form method="post" action="/admin/delete-category" data-vw-confirm="Warengruppe „{esc(name)}“ löschen?">'
                    f'<input type="hidden" name="name" value="{esc(name)}"><button class="danger" type="submit">Löschen</button></form>'
                )
            zeilen.append(f"""
            <tr data-suche="{esc(name)}">
                <td><b>{esc(name)}</b></td>
                <td class="zahl"><a href="/admin/products?gruppe={esc(normalize_text_key(name))}">{anzahl}</a></td>
                <td>
                    <form method="post" action="/admin/rename-category" class="vw-inline-form">
                        <input type="hidden" name="old_name" value="{esc(name)}">
                        <input name="new_name" value="{esc(name)}" aria-label="Neuer Name für {esc(name)}" required>
                        <button class="button" type="submit">Umbenennen</button>
                    </form>
                </td>
                <td>{loeschen}</td>
            </tr>""")
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Sortiment', 'Warengruppen ordnen die Produkte im Bestellbereich.', '', SORTIMENT_REITER, 'kategorien')}
        <section class="vw-karte vw-schmal">
            <form method="post" action="/admin/add-category" class="vw-inline-form">
                <label class="vw-wachsen">Neue Warengruppe<input name="name" required placeholder="z. B. Saisonware"></label>
                <button class="primary" type="submit">Anlegen</button>
            </form>
            <p class="vw-klein">Bitte kein Komma im Namen – „&amp;“ geht (z. B. „Milchprodukte &amp; Eier“).</p>
        </section>
        {suchfeld("gruppenSuche", "Warengruppe suchen", ".vw-tabelle tr[data-suche]", einheit="Warengruppen") if len(zeilen) > 5 else ""}
        <div class="vw-tabelle-wrap">
            <table class="vw-tabelle">
                <tr><th>Warengruppe</th><th class="zahl">Produkte</th><th>Umbenennen</th><th></th></tr>
                {''.join(zeilen) or '<tr><td colspan="4">Noch keine Warengruppen.</td></tr>'}
            </table>
        </div>
        <p class="vw-klein">Beim Umbenennen ändert sich der Name automatisch bei allen Produkten dieser Gruppe. Gibt es den neuen Namen schon, werden beide Gruppen zusammengelegt.</p>
        """
        self.admin_seite("Warengruppen", body)

    def handle_add_category(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        name = self.form_value(form, "name").strip()
        fehler = gruppenname_pruefen(name)
        if fehler:
            return self.redirect("/admin/categories?error=" + quote_plus(fehler))
        ensure_category(name)
        self.redirect("/admin/categories?msg=" + quote_plus(f"Warengruppe „{name}“ angelegt."))

    def handle_rename_category(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        old_name = self.form_value(form, "old_name").strip()
        new_name = self.form_value(form, "new_name").strip()
        fehler = gruppenname_pruefen(new_name)
        if fehler:
            return self.redirect("/admin/categories?error=" + quote_plus(fehler))
        if not old_name or old_name == new_name:
            return self.redirect("/admin/categories")
        geaendert = rename_category(old_name, new_name)
        self.redirect("/admin/categories?msg=" + quote_plus(f"„{old_name}“ heißt jetzt „{new_name}“. {geaendert} Produkt(e) angepasst."))

    # ---------------------------------------------------------- Import mit Vorschau
    def import_vorschau_pfad(self, token):
        token = re.sub(r"[^a-f0-9]", "", str(token or ""))[:32]
        if not token:
            return ""
        ordner = os.path.join(DATA_DIR, "import_vorschau")
        os.makedirs(ordner, exist_ok=True)
        return os.path.join(ordner, token + ".json")

    def show_import(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        pfad = self.import_vorschau_pfad(self.query_text(query, "vorschau"))
        vorschau_html = ""
        if pfad and os.path.exists(pfad):
            with open(pfad, "r", encoding="utf-8") as f:
                daten = json.load(f)
            zeilen = daten.get("zeilen", [])
            neu = sum(1 for z in zeilen if z["aktion"] == "neu")
            aendern = sum(1 for z in zeilen if z["aktion"] == "aendern")
            gleich = sum(1 for z in zeilen if z["aktion"] == "gleich")
            fehler = sum(1 for z in zeilen if z["aktion"] == "fehler")
            marken = {
                "neu": '<span class="vw-marke gruen">neu</span>',
                "aendern": '<span class="vw-marke honig">wird geändert</span>',
                "gleich": '<span class="vw-marke grau">schon vorhanden</span>',
                "fehler": '<span class="vw-marke rot">fehlt etwas</span>',
            }
            tabelle = "".join(
                f'<tr><td>{marken[z["aktion"]]}</td><td>{esc(z["name"])}</td><td>{esc(z["package_size"])}</td><td>{esc(z["source"])}</td><td>{esc(z["category"])}</td><td class="vw-klein">{esc(z.get("hinweis", ""))}</td></tr>'
                for z in sorted(zeilen, key=lambda z: ["fehler", "neu", "aendern", "gleich"].index(z["aktion"]))
            )
            vorschau_html = f"""
            <section class="vw-karte">
                <div class="vw-karte-kopf"><h3>Vorschau: {esc(daten.get('dateiname', ''))}</h3></div>
                <p><b>{neu}</b> neu · <b>{aendern}</b> werden geändert · <b>{gleich}</b> schon vorhanden (bleiben, wie sie sind) · <b>{fehler}</b> mit fehlenden Angaben (werden übersprungen)</p>
                <p class="vw-klein">Ein Produkt gilt als „schon vorhanden“, wenn Name und Gebinde übereinstimmen. Dann werden nur Warengruppe und Händler aktualisiert – es entsteht kein doppeltes Produkt.</p>
                <div class="vw-karte-fuss">
                    <form method="post" action="/admin/import-confirm"><input type="hidden" name="token" value="{esc(self.query_text(query, 'vorschau'))}"><button class="primary" type="submit" {'disabled' if not (neu or aendern) else ''}>Jetzt übernehmen</button></form>
                    <a class="button" href="/admin/import">Abbrechen</a>
                </div>
                <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th></th><th>Produkt</th><th>Gebinde</th><th>Händler</th><th>Warengruppe</th><th></th></tr>{tabelle}</table></div>
            </section>"""
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Sortiment', 'Viele Produkte auf einmal aus einer Excel- oder CSV-Datei übernehmen.', '', SORTIMENT_REITER, 'import')}
        {vorschau_html}
        <div class="vw-raster-2">
            <section class="vw-karte">
                <h3>Datei hochladen</h3>
                <form method="post" action="/admin/import-products" enctype="multipart/form-data" class="vw-formular">
                    <label>CSV- oder Excel-Datei<input type="file" name="import_file" accept=".csv,.xlsx,.xlsm,text/csv" required></label>
                    <p class="vw-klein">Du siehst zuerst eine Vorschau. Gespeichert wird erst, wenn du „Jetzt übernehmen“ klickst.</p>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">Vorschau anzeigen</button></div>
                </form>
            </section>
            <section class="vw-karte">
                <h3>So muss die Datei aussehen</h3>
                <div class="vw-tabelle-wrap"><table class="vw-tabelle">
                    <tr><th>Spalte</th><th>Pflicht</th><th>Beispiel</th></tr>
                    <tr><td>Produktname</td><td>ja</td><td>Kaffeebecher 200 ml</td></tr>
                    <tr><td>Gebindegröße</td><td>ja</td><td>Karton à 100 Stück</td></tr>
                    <tr><td>Bezugsquelle</td><td>ja</td><td>Hefe van Haag</td></tr>
                    <tr><td>Kategorie</td><td>nein</td><td>Becher &amp; Verpackung</td></tr>
                </table></div>
                <p class="vw-klein">Neue Produkte sind für alle Standorte sichtbar. Bilder lassen sich danach einzeln ergänzen.</p>
                <a class="button" href="/admin/import-template.csv">⬇ Musterdatei herunterladen</a>
            </section>
        </div>
        """
        self.admin_seite("Import", body)

    def handle_import_products(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        uploaded = form.get("import_file")
        if not isinstance(uploaded, UploadedFile) or not uploaded.content:
            return self.redirect("/admin/import?error=" + quote_plus("Bitte eine CSV- oder Excel-Datei auswählen."))
        if len(uploaded.content) > MAX_IMPORT_BYTES:
            return self.redirect("/admin/import?error=" + quote_plus("Die Importdatei ist zu groß. Bitte maximal 5 MB hochladen."))
        try:
            rows = parse_import_file(uploaded)
        except Exception as exc:
            return self.redirect("/admin/import?error=" + quote_plus(str(exc)))
        vorhandene = {}
        for p in get_products(False):
            vorhandene[(normalize_text_key(p["name"]), normalize_text_key(p["package_size"]))] = p
        zeilen = []
        gesehen = set()
        for row in rows:
            name = (row.get("name") or "").strip()
            package_size = (row.get("package_size") or "").strip()
            source = (row.get("source") or "").strip()
            category = category_text(split_categories(row.get("category") or "Allgemein"))
            zeile = {"name": name, "package_size": package_size, "source": source, "category": category, "aktion": "neu", "id": None, "hinweis": ""}
            schluessel = (normalize_text_key(name), normalize_text_key(package_size))
            if not (name and package_size and source):
                zeile["aktion"] = "fehler"
                fehlt = [t for t, v in (("Name", name), ("Gebinde", package_size), ("Händler", source)) if not v]
                zeile["hinweis"] = "Es fehlt: " + ", ".join(fehlt)
            elif schluessel in gesehen:
                zeile["aktion"] = "fehler"
                zeile["hinweis"] = "Steht doppelt in der Datei"
            elif schluessel in vorhandene:
                alt = vorhandene[schluessel]
                zeile["id"] = alt["id"]
                unterschiede = []
                if normalize_text_key(alt["source"]) != normalize_text_key(source):
                    unterschiede.append(f'Händler: {alt["source"]} → {source}')
                if {normalize_text_key(c) for c in product_categories(alt)} != {normalize_text_key(c) for c in split_categories(category)}:
                    unterschiede.append(f'Gruppe: {category_text(product_categories(alt))} → {category}')
                zeile["aktion"] = "aendern" if unterschiede else "gleich"
                zeile["hinweis"] = "; ".join(unterschiede)
            gesehen.add(schluessel)
            zeilen.append(zeile)
        if not zeilen:
            return self.redirect("/admin/import?error=" + quote_plus("In der Datei wurden keine Zeilen gefunden."))
        token = uuid.uuid4().hex
        with open(self.import_vorschau_pfad(token), "w", encoding="utf-8") as f:
            json.dump({"dateiname": uploaded.filename or "", "zeilen": zeilen}, f, ensure_ascii=False)
        self.redirect("/admin/import?vorschau=" + token)

    def handle_import_confirm(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        pfad = self.import_vorschau_pfad(self.form_value(form, "token"))
        if not pfad or not os.path.exists(pfad):
            return self.redirect("/admin/import?error=" + quote_plus("Die Vorschau ist abgelaufen. Bitte die Datei noch einmal hochladen."))
        with open(pfad, "r", encoding="utf-8") as f:
            zeilen = json.load(f).get("zeilen", [])
        con = db()
        category_map = {}
        for zeile in zeilen:
            if zeile["aktion"] in ("neu", "aendern"):
                for category in split_categories(zeile["category"]):
                    if category not in category_map:
                        category_map[category] = ensure_category_in_connection(con, category, active=1)
        sync_category_metadata(con)
        neu = geaendert = 0
        jetzt = datetime.now().isoformat(timespec="seconds")
        for zeile in zeilen:
            kategorien = category_text([category_map.get(c, c) for c in split_categories(zeile["category"])])
            if zeile["aktion"] == "neu":
                con.execute(
                    "INSERT INTO products (name, package_size, category, source, visible_to, image_filename, created_at, unternehmen_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (zeile["name"], zeile["package_size"], kategorien, zeile["source"], ALL_LOCATIONS_KEY, None, jetzt, unternehmen_jetzt()),
                )
                neu += 1
            elif zeile["aktion"] == "aendern" and zeile.get("id"):
                con.execute("UPDATE products SET category=?, source=? WHERE id=? AND deleted_at IS NULL", (kategorien, zeile["source"], zeile["id"]))
                geaendert += 1
        con.commit()
        con.close()
        os.remove(pfad)
        self.redirect("/admin/products?msg=" + quote_plus(f"Import übernommen: {neu} neu, {geaendert} geändert."))

    # =================================================================
    #   Bestellungen: Offen · Einkaufsliste · Erledigt · Rechnungsstellung
    # =================================================================
    def bestell_karte(self, order, ansicht, items=None):
        if items is None:
            items = get_order_items(order["id"])
        offen_items = [i for i in items if not i["completed_at"]]
        erledigt = bool(order["completed_at"])
        zeilen = "".join(
            f'<tr class="{"ist-erledigt" if i["completed_at"] else ""}">'
            f'<td><label class="vw-auswahl"><input type="checkbox" name="item_{i["id"]}" value="1" form="positionen-{order["id"]}" aria-label="{esc(i["product_name"])} auswählen"></label></td>'
            f'<td><b>{esc(i["product_name"])}</b><small class="vw-klein-block">{esc(i["category"] or "")}</small></td>'
            f'<td>{esc(i["package_size"])}</td><td>{esc(i["source"])}'
            f'{("<small class=vw-klein-block>geändert, ursprünglich: " + esc(i["quelle_urspruenglich"]) + "</small>") if ("quelle_urspruenglich" in i.keys() and i["quelle_urspruenglich"]) else ""}</td>'
            f'<td class="zahl"><b>{esc(i["quantity"])}</b></td>'
            f'<td>{ERLEDIGT_MARKE if i["completed_at"] else ""}</td></tr>'
            for i in sorted(items, key=lambda i: ((i["source"] or "").lower(), (i["product_name"] or "").lower()))
        )
        bild = f'<a class="button" href="/order-images/{esc(order["order_image_filename"])}" target="_blank" rel="noopener">Foto</a>' if order["order_image_filename"] else ""
        if erledigt:
            status_knopf = f"""<form method="post" action="/admin/orders/status"><input type="hidden" name="order_{order['id']}" value="1"><input type="hidden" name="completed" value="0"><input type="hidden" name="return_location" value="{ansicht}"><button class="button" type="submit">Wieder öffnen</button></form>"""
            loeschen = f"""<form method="post" action="/admin/orders/delete" data-vw-confirm="Bestellung {esc(order['order_number'])} endgültig löschen?"><input type="hidden" name="order_{order['id']}" value="1"><input type="hidden" name="return_location" value="{ansicht}"><button class="danger" type="submit">Löschen</button></form>"""
        else:
            status_knopf = f"""<form method="post" action="/admin/orders/status"><input type="hidden" name="order_{order['id']}" value="1"><input type="hidden" name="completed" value="1"><input type="hidden" name="return_location" value="{ansicht}"><button class="primary" type="submit">✓ Erledigt</button></form>"""
            loeschen = ""
        notiz = f'<p class="vw-bemerkung">„{esc(order["note"])}“</p>' if order["note"] else ""
        unter = f'{esc(freundliches_datum(order["created_at"]))} · {esc(order["order_number"])} · {esc(order["ordered_by"] or "")}'
        if erledigt:
            unter += f' · erledigt {esc(order["completed_at"])}'
        teil = f'{len(offen_items)} von {len(items)} offen' if (not erledigt and 0 < len(offen_items) < len(items)) else (f'{len(items)} Positionen' if len(items) != 1 else '1 Position')
        such_text = " ".join([order["location"] or "", order["order_number"] or "", order["ordered_by"] or "",
                              order["note"] or ""] + [f'{i["product_name"]} {i["source"] or ""}' for i in items])
        return f"""
        <div class="vw-bestellung-wrap {'ist-erledigt' if erledigt else ''}" id="order-{order['id']}" data-suche="{esc(such_text)}">
        <label class="vw-auswahl"><input class="vw-bestell-check" type="checkbox" name="order_{order['id']}" value="1" form="sammelForm" aria-label="Bestellung {esc(order['order_number'])} auswählen"></label>
        <details class="vw-bestellung">
            <summary>
                <span class="vw-bestellung-text"><b>{esc(order['location'])}</b><small>{unter}</small>{notiz}</span>
                <span class="vw-marke {'grau' if erledigt else 'blau'}">{teil}</span>
            </summary>
            <div class="vw-bestellung-inhalt">
                <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th></th><th>Produkt</th><th>Gebinde</th><th>Händler</th><th class="zahl">Menge</th><th></th></tr>{zeilen or '<tr><td colspan="6">Keine Positionen gespeichert.</td></tr>'}</table></div>
                <form id="positionen-{order['id']}" method="post" action="/admin/order-items/status" class="vw-knopfreihe vw-klein-knopfe">
                    <input type="hidden" name="return_order" value="{order['id']}">
                    <input type="hidden" name="return_location" value="{ansicht}">
                    <span class="vw-klein">Markierte Positionen:</span>
                    <button class="button" type="submit" name="completed" value="1">abhaken</button>
                    <button class="button" type="submit" name="completed" value="0">wieder öffnen</button>
                    <button class="danger" type="submit" formaction="/admin/order-items/delete" data-vw-confirm="Markierte Positionen aus der Bestellung löschen?">löschen</button>
                </form>
                <div class="vw-knopfreihe">
                    <a class="button" href="{esc(pdf_viewer_href(order['pdf_filename']))}">PDF</a>{bild}{status_knopf}{loeschen}
                </div>
            </div>
        </details>
        </div>"""

    def seitenwahl(self, basis, seite, gesamt):
        if gesamt <= 1:
            return ""
        zurueck = f'<a class="button" href="{esc(basis)}&seite={seite - 1}">← Vorherige</a>' if seite > 1 else ""
        weiter = f'<a class="button" href="{esc(basis)}&seite={seite + 1}">Nächste →</a>' if seite < gesamt else ""
        return f'<nav class="vw-knopfreihe" aria-label="Seiten">{zurueck}<span class="vw-klein">Seite {seite} von {gesamt}</span>{weiter}</nav>'

    def pdf_meldung(self, pdf):
        if not pdf:
            return ""
        return (
            f'<div class="vw-meldung ok">PDF ist fertig. '
            f'<a class="button primary" href="{esc(pdf_download_href(pdf))}">Herunterladen</a>'
            f'<a class="button" href="{esc(pdf_direct_href(pdf))}" target="_blank" rel="noopener">Öffnen / Drucken</a></div>'
        )

    def show_admin_orders(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        ansicht = self.query_text(query, "ansicht") or "offen"
        if ansicht not in ("offen", "erledigt", "rechnung"):
            ansicht = "offen"
        standort = self.query_text(query, "standort")
        suche = self.query_text(query, "q").strip()
        try:
            seite = max(1, int(self.query_text(query, "seite") or 1))
        except ValueError:
            seite = 1
        uid = unternehmen_jetzt()
        con = db()
        offene_anzahl, alle_anzahl = bw.bestell_zahlen(con, uid)
        con.close()
        kopf = admin_kopf(
            "Bestellungen",
            f"{offene_anzahl} offen · {alle_anzahl} insgesamt",
            "",
            [(k, (f"{l} ({offene_anzahl})" if k == "offen" else l), h) for k, l, h in BESTELL_REITER],
            ansicht,
        )
        meldungen = admin_meldungen(self.query_text(query, "msg"), self.query_text(query, "error")) + self.pdf_meldung(self.query_text(query, "pdf"))

        if ansicht == "rechnung":
            zeilen = "".join(
                f'<tr><td>{esc(r["location"]["name"])}</td><td><b>{esc(r["item"]["title"])}</b>'
                f'{"<small class=vw-klein-block>" + esc(r["item"].get("note", "")) + "</small>" if r["item"].get("note") else ""}</td>'
                f'<td>{esc(r["item"].get("pickup_date") and format_iso_date(r["item"]["pickup_date"]) or "–")}</td><td>{esc(r.get("updated_at") or "–")}</td></tr>'
                for r in cockpit_invoice_orders()
            )
            body = f"""{meldungen}{kopf}
            <p class="vw-klein">Kundenaufträge, die ein Standort als „abgeholt – Rechnung schreiben“ markiert hat.</p>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Standort</th><th>Auftrag</th><th>Abholung</th><th>Markiert am</th></tr>{zeilen or '<tr><td colspan="4">Gerade wartet nichts auf eine Rechnung.</td></tr>'}</table></div>
            <p class="vw-klein">Kundenaufträge legst du unter <a href="/admin/aufgaben?art=auftraege">Team › Aufgaben &amp; Aufträge</a> an.</p>"""
            return self.admin_seite("Rechnungsstellung", body)

        erledigt_ansicht = ansicht == "erledigt"
        monat = (self.query_text(query, "monat") or current_month()) if erledigt_ansicht else ""
        con = db()
        # AP05: Filter, Seitenwahl und Zählung im Server – nie alle Bestellungen auf einmal laden
        liste, gesamt = bw.bestellliste(con, uid, erledigt_ansicht, standort, monat, suche, seite, ORDERS_PRO_SEITE)
        positionen_je = bw.positionen_zu(con, uid, [o["id"] for o in liste])
        standorte_in_liste = bw.bestell_standorte(con, uid, erledigt_ansicht)
        monate = bw.bestell_monate(con, uid) if erledigt_ansicht else []
        con.close()
        seiten_gesamt = max(1, -(-gesamt // ORDERS_PRO_SEITE))
        basis_link = f"/admin/orders?ansicht={ansicht}&monat={quote_plus(monat)}&q={quote_plus(suche)}"
        chips = "".join(
            f'<a class="vw-chip" aria-pressed="{"true" if s == standort else "false"}" href="{basis_link}&standort={quote_plus(s)}">{esc(s)}</a>'
            for s in standorte_in_liste
        )
        chips = (f'<a class="vw-chip" aria-pressed="{"false" if standort else "true"}" href="{basis_link}">Alle Standorte</a>' + chips) if len(standorte_in_liste) > 1 else ""
        monat_auswahl = ""
        if ansicht == "erledigt":
            optionen = '<option value="alle">Alle Monate</option>' + "".join(
                f'<option value="{m}" {"selected" if m == monat else ""}>{esc(datetime.strptime(m, "%Y-%m").strftime("%m/%Y"))}</option>' for m in monate
            )
            if monat not in monate and monat != "alle":
                optionen = f'<option value="{esc(monat)}" selected>{esc(monat)}</option>' + optionen
            monat_auswahl = f'<form method="get" action="/admin/orders" class="vw-werkzeug"><input type="hidden" name="ansicht" value="erledigt"><select name="monat" data-auto-submit aria-label="Monat">{optionen}</select></form>'

        karten = []
        letzter_tag = None
        for order in liste:
            tag = order_day_key(order)
            if ansicht == "erledigt" and tag != letzter_tag:
                karten.append(f'<h3 class="vw-tag">{esc(freundliches_datum(order["created_at"], mit_zeit=False))}</h3>')
                letzter_tag = tag
            karten.append(self.bestell_karte(order, ansicht, positionen_je.get(order["id"], [])))
        if ansicht == "offen":
            leer = '<p class="vw-leer">Keine offenen Bestellungen. 👍</p>'
            sammel_knoepfe = (
                '<button type="submit" class="vw-hell">Als ein PDF</button>'
                '<button type="submit" class="vw-hell" formaction="/admin/orders/status" name="completed" value="1">✓ Erledigt</button>'
            )
            alle_pdf = ""
            if offene_anzahl:
                alle_pdf = (
                    '<form method="post" action="/admin/orders/combined-pdf" class="vw-knopfreihe">'
                    f'<input type="hidden" name="alle_offenen" value="1"><input type="hidden" name="standort" value="{esc(standort)}">'
                    f'<input type="hidden" name="return_location" value="offen"><button class="button" type="submit">'
                    f'{"Alle offenen dieses Standorts" if standort else "Alle offenen"} als ein PDF</button>'
                    '<a class="button primary" href="/admin/einkauf">Einkaufsliste nach Händler</a></form>'
                )
        else:
            leer = '<p class="vw-leer">In diesem Zeitraum gibt es keine erledigten Bestellungen.</p>'
            sammel_knoepfe = (
                '<button type="submit" class="vw-hell">Als ein PDF</button>'
                '<button type="submit" class="vw-hell" formaction="/admin/orders/status" name="completed" value="0">Wieder öffnen</button>'
                '<button type="submit" class="vw-gefahr-hell" formaction="/admin/orders/delete" data-vw-confirm="Ausgewählte Bestellungen endgültig löschen?">Löschen</button>'
            )
            alle_pdf = ""
        body = f"""{meldungen}{kopf}
        {monat_auswahl}
        {f'<div class="vw-chips">{chips}</div>' if chips else ''}
        {alle_pdf}
        <form method="get" action="/admin/orders" class="vw-werkzeug">
            <input type="hidden" name="ansicht" value="{esc(ansicht)}"><input type="hidden" name="monat" value="{esc(monat)}"><input type="hidden" name="standort" value="{esc(standort)}">
            <input type="search" name="q" value="{esc(suche)}" placeholder="Bestellung suchen – Nummer, Name, Standort oder Produkt" aria-label="Bestellung suchen">
            <button class="button" type="submit">Suchen</button>
        </form>
        <p class="vw-klein">{gesamt} Bestellung(en){f" · Seite {seite} von {seiten_gesamt}" if seiten_gesamt > 1 else ""}</p>
        <div class="vw-bestellliste">{''.join(karten) or leer}</div>
        {self.seitenwahl(basis_link + f"&standort={quote_plus(standort)}", seite, seiten_gesamt)}
        <form id="sammelForm" method="post" action="/admin/orders/combined-pdf">
            <input type="hidden" name="return_location" value="{ansicht}">
            <div class="vw-massenleiste" id="vwSammelLeiste" hidden>
                <span id="vwSammelZahl">0 ausgewählt</span>{sammel_knoepfe}
            </div>
        </form>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Bestellungen", body)

    # Die Einkaufslisten zeigt seit AP05 verwaltung_bestellungen.seite_einkauf (mit Kostenschätzung).
    def handle_einkauf_pdf(self):
        """Altes Formular: Das Lieferanten-PDF gibt es nur noch mit Preisen und nur für Berechtigte (AP05-Nachbesserung)."""
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        quelle = self.form_value(form, "source").strip()
        self.redirect("/admin/einkauf/lieferant.pdf?quelle=" + quote_plus(quelle))

    def handle_einkauf_erledigt(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        quelle = self.form_value(form, "source").strip()
        if quelle:
            item_ids = [i for e in einkaufsliste_offen().get(quelle, {}).values() for i in e["item_ids"]]
        else:
            item_ids = [key[5:] for key, value in form.items() if key.startswith("item_") and value]
        if not item_ids:
            return self.redirect("/admin/einkauf?error=" + quote_plus("Nichts zum Abhaken gefunden."))
        set_order_items_completed(item_ids, completed=True)
        fertig = bestellungen_automatisch_erledigen()
        text = f"{len(item_ids)} Position(en) abgehakt."
        if fertig:
            text += f" {fertig} Bestellung(en) sind damit komplett erledigt."
        self.redirect("/admin/einkauf?msg=" + quote_plus(text))

    # =================================================================
    #   Team: Zeiten · Personen · Aufgaben & Aufträge · Auswertung
    # =================================================================
    def team_kopf(self, aktiv, unter="", aktionen=""):
        return admin_kopf("Team", unter, aktionen, TEAM_REITER, aktiv)

    def zeit_eintrag_karte(self, entry, month, mitarbeiter_namen, zeige_person=False):
        namen = list(mitarbeiter_namen)
        if entry["employee_name"] and entry["employee_name"] not in namen:
            namen.append(entry["employee_name"])
        status = "nachträglich geändert" if entry["edited"] else "so eingetragen"
        notiz = f'<small class="vw-notiz">„{esc(entry["note"])}“</small>' if entry["note"] else ""
        person = f'<b>{esc(entry["employee_name"])}</b>' if zeige_person else f'<span class="vw-schicht-datum">{esc(freundliches_datum(entry["work_date"], mit_zeit=False))}</span>'
        return f"""
        <details class="vw-schicht">
            <summary>
                <span class="vw-schicht-erst">{person}</span>
                <span class="vw-schicht-zeit">{esc(entry['start_time'])}–{esc(entry['end_time'])}</span>
                <span class="vw-schicht-ort">{esc(entry['work_location'])}{notiz}</span>
                <b class="vw-schicht-dauer">{esc(stunden_text(entry['duration_minutes']))}</b>
                <span class="vw-schicht-stift" aria-hidden="true">✎</span>
            </summary>
            <form method="post" action="/admin/time/update" class="vw-formular vw-schicht-form">
                <input type="hidden" name="id" value="{entry['id']}">
                <div class="vw-drei">
                    <label>Datum<input name="work_date" type="date" value="{esc(entry['work_date'])}" required></label>
                    <label>Anfang<input name="start_time" type="time" step="900" value="{esc(entry['start_time'])}" required></label>
                    <label>Ende<select name="end_time">{option_html(time_options(), entry['end_time'])}</select></label>
                </div>
                <div class="vw-zwei">
                    <label>Person<select name="employee_name" required>{option_html(namen, entry['employee_name'])}</select></label>
                    <label>Einsatzort<input name="work_location" value="{esc(entry['work_location'])}" required></label>
                </div>
                <label>Vorkommnisse<textarea name="note" rows="2">{esc(entry['note'])}</textarea></label>
                <div class="vw-knopfreihe"><span class="vw-klein">{esc(status)}</span><span class="vw-wachsen"></span>
                    <button class="primary" type="submit">Speichern</button>
                    <button class="danger" type="submit" form="loeschen-{entry['id']}">Löschen</button>
                </div>
            </form>
            <form id="loeschen-{entry['id']}" method="post" action="/admin/time/delete" data-vw-confirm="Diese Schicht wirklich löschen?"><input type="hidden" name="id" value="{entry['id']}"><input type="hidden" name="month" value="{esc(month)}"></form>
        </details>"""

    def show_admin_time(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        month = self.query_text(query, "month") or current_month()
        if not re.match(r"^\d{4}-\d{2}$", month):
            month = current_month()
        ansicht = self.query_text(query, "ansicht") or "uebersicht"
        person_filter = self.query_text(query, "person")
        ort_filter = self.query_text(query, "work_location")
        entries = get_time_entries(month, "", ort_filter)
        by_employee, by_location, matrix = summarize_time_entries(entries)
        settings_by_key = employee_settings_map()
        aktive_namen = get_time_employee_names(active_only=True)
        alle_namen = get_time_employee_names(active_only=False)
        locations = get_locations()
        jahr, mon = int(month[:4]), int(month[5:])
        vorher = f"{jahr - (mon == 1)}-{12 if mon == 1 else mon - 1:02d}"
        nachher = f"{jahr + (mon == 12)}-{1 if mon == 12 else mon + 1:02d}"
        monatsnamen = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
        monat_text = f"{monatsnamen[mon - 1]} {jahr}"
        def link(**extra):
            werte = {"month": month, "ansicht": ansicht, "work_location": ort_filter, "person": person_filter}
            werte.update(extra)
            return "/admin/time?" + urlencode({k: v for k, v in werte.items() if v})

        # ---- Kennzahlen
        summe_ist = sum(by_employee.values())
        summe_lohn = 0
        zeilen = []
        namen = sorted(set(by_employee) | set(aktive_namen), key=str.lower)
        max_ist = max([by_employee.get(n, 0) for n in namen] + [1])
        for name in namen:
            ist = by_employee.get(name, 0)
            einstellungen = settings_by_key.get(normalize_text_key(name), {})
            soll = int(round(parse_decimal(einstellungen.get("monthly_hours", 0)) * 60))
            _h, _u, lohn = employee_payroll_values(name, ist, settings_by_key)
            summe_lohn += lohn
            anzahl = sum(1 for e in entries if (e["employee_name"] or "Ohne Namen") == name)
            if soll:
                diff = ist - soll
                diff_html = f'<span class="{"plus" if diff > 0 else ("minus" if diff < 0 else "")}">{esc(stunden_kurz(diff, mit_vorzeichen=True))}</span>'
                prozent = min(100, round(100 * ist / soll)) if soll else 0
                balken = f'<span class="vw-balken" title="{prozent} % vom Soll"><span style="width:{prozent}%"></span></span>'
            else:
                diff_html = '<span class="vw-klein">–</span>'
                balken = f'<span class="vw-balken grau"><span style="width:{round(100 * ist / max_ist)}%"></span></span>'
            weg = "" if name in aktive_namen or name not in alle_namen else ' <span class="vw-marke grau">ausgeschieden</span>'
            zeilen.append(f"""
            <tr class="vw-klickzeile" data-href="{esc(link(ansicht='schichten', person=name))}">
                <td><a href="{esc(link(ansicht='schichten', person=name))}"><b>{esc(name)}</b></a>{weg}</td>
                <td class="zahl">{esc(stunden_kurz(soll)) if soll else '–'}</td>
                <td class="zahl"><b>{esc(stunden_kurz(ist))}</b>{balken}</td>
                <td class="zahl">{diff_html}</td>
                <td class="zahl">{esc(format_money(lohn)) if lohn else '–'}</td>
            </tr>""")
        personen_tabelle = f"""
        <section class="vw-karte">
            <div class="vw-karte-kopf"><h3>Stunden je Person</h3><span class="vw-klein">Name anklicken = Schichten ansehen</span></div>
            <div class="vw-tabelle-wrap vw-ohne-rand"><table class="vw-tabelle">
                <tr><th>Person</th><th class="zahl">Soll (Std.)</th><th class="zahl">Ist (Std.)</th><th class="zahl">+/−</th><th class="zahl">Lohn</th></tr>
                {''.join(zeilen) or '<tr><td colspan="5">Noch keine Personen angelegt.</td></tr>'}
                <tr class="summe"><td>Gesamt</td><td></td><td class="zahl">{esc(stunden_kurz(summe_ist))}</td><td></td><td class="zahl">{esc(format_money(summe_lohn))}</td></tr>
            </table></div>
        </section>"""

        max_ort = max(list(by_location.values()) + [1])
        ort_karten = []
        for ort, minuten in sorted(by_location.items(), key=lambda i: -i[1]):
            leute = sorted(((p, orte.get(ort, 0)) for p, orte in matrix.items() if orte.get(ort)), key=lambda i: -i[1])
            leute_html = "".join(f'<li><span>{esc(p)}</span><b>{esc(stunden_text(m))}</b></li>' for p, m in leute)
            anteil = round(100 * minuten / summe_ist) if summe_ist else 0
            ort_karten.append(f"""
            <div class="vw-ort">
                <div class="vw-ort-kopf"><b>{esc(ort)}</b><span>{esc(stunden_text(minuten))} · {anteil} %</span></div>
                <span class="vw-balken dick"><span style="width:{round(100 * minuten / max_ort)}%"></span></span>
                <ul class="vw-ort-leute">{leute_html}</ul>
            </div>""")
        orte_karte = f"""
        <section class="vw-karte">
            <div class="vw-karte-kopf"><h3>Stunden je Standort</h3></div>
            {''.join(ort_karten) or '<p class="vw-leer">In diesem Monat noch keine Schichten.</p>'}
        </section>"""

        heute_iso = today_iso()
        heute = [e for e in get_time_entries(current_month()) if e["work_date"] == heute_iso]
        kennzahlen = f"""
        <div class="vw-kennzahlen">
            <div><small>Stunden {esc(monatsnamen[mon - 1])}</small><b>{esc(stunden_text(summe_ist))}</b></div>
            <div><small>Lohnsumme</small><b>{esc(format_money(summe_lohn))}</b></div>
            <div><small>Schichten</small><b>{len(entries)}</b></div>
            <div><small>Heute im Dienst</small><b>{len(heute)}</b><span class="vw-klein">{esc(", ".join(e["employee_name"] for e in heute)) or "noch niemand"}</span></div>
        </div>"""

        # ---- Ansicht "Schichten": nach Tagen
        if ansicht == "schichten":
            liste = [e for e in entries if not person_filter or e["employee_name"] == person_filter]
            tage = {}
            for e in liste:
                tage.setdefault(e["work_date"], []).append(e)
            bloecke = []
            for tag in sorted(tage, reverse=True):
                schichten = sorted(tage[tag], key=lambda e: (e["start_time"] or "", e["employee_name"] or ""))
                summe = sum(e["duration_minutes"] or 0 for e in schichten)
                bloecke.append(
                    f'<div class="vw-tag-kopf"><h3 class="vw-tag">{esc(tag_titel(tag))}</h3><span class="vw-klein">{esc(stunden_text(summe))}</span></div>'
                    f'<div class="vw-schichtliste">{"".join(self.zeit_eintrag_karte(e, month, alle_namen, zeige_person=True) for e in schichten)}</div>'
                )
            personen_chips = f'<a class="vw-chip" aria-pressed="{"false" if person_filter else "true"}" href="{esc(link(person=""))}">Alle</a>' + "".join(
                f'<a class="vw-chip" aria-pressed="{"true" if n == person_filter else "false"}" href="{esc(link(person=n))}">{esc(n)}</a>'
                for n in sorted(by_employee, key=str.lower)
            )
            person_info = ""
            if person_filter:
                ist = by_employee.get(person_filter, 0)
                soll = int(round(parse_decimal(settings_by_key.get(normalize_text_key(person_filter), {}).get("monthly_hours", 0)) * 60))
                diff = f" · {stunden_text(ist - soll, mit_vorzeichen=True)}" if soll else ""
                person_info = f'<p class="vw-person-info"><b>{esc(person_filter)}</b>: {esc(stunden_text(ist))}' + (f" von {esc(stunden_text(soll))} Soll{esc(diff)}" if soll else "") + f' · {len(liste)} Schichten</p>'
            inhalt = f"""
            <div class="vw-chips">{personen_chips}</div>
            {person_info}
            {''.join(bloecke) or '<p class="vw-leer">Keine Schichten in diesem Monat.</p>'}"""
        else:
            inhalt = f'{kennzahlen}<div class="vw-raster-zeiten">{personen_tabelle}{orte_karte}</div>'

        settings = load_settings()
        log = latest_time_export_log()
        export_status = settings.get("last_auto_time_export_status") or (f"{log['created_at']}: {log['status']}" if log else "noch nicht gelaufen")
        ort_optionen = '<option value="">Alle Standorte</option>' + "".join(
            f'<option value="{esc(l["name"])}" {"selected" if l["name"] == ort_filter else ""}>{esc(l["name"])}</option>' for l in locations
        )
        zeit_optionen = '<option value="">–</option>' + option_html(time_options())
        unterreiter = (
            f'<div class="vw-umschalter"><a href="{esc(link(ansicht="uebersicht", person=""))}" {AKTIV_ATTR if ansicht != "schichten" else ""}>Übersicht</a>'
            f'<a href="{esc(link(ansicht="schichten"))}" {AKTIV_ATTR if ansicht == "schichten" else ""}>Alle Schichten</a></div>'
        )
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.team_kopf('zeiten', '', '<button type="button" class="primary" data-dialog="schichtNachtragen">+ Schicht nachtragen</button>' + f'<a class="button" href="/admin/time/export?month={esc(month)}">Monat exportieren</a>')}
        <div class="vw-werkzeug vw-monatsleiste">
            <div class="vw-monat">
                <a class="button vw-rund" href="{esc(link(month=vorher))}" aria-label="Monat davor">‹</a>
                <b>{esc(monat_text)}</b>
                <a class="button vw-rund" href="{esc(link(month=nachher))}" aria-label="Monat danach">›</a>
            </div>
            {unterreiter}
            <form method="get" action="/admin/time"><input type="hidden" name="month" value="{esc(month)}"><input type="hidden" name="ansicht" value="{esc(ansicht)}"><input type="hidden" name="person" value="{esc(person_filter)}">
                <select name="work_location" data-auto-submit aria-label="Standort">{ort_optionen}</select></form>
        </div>
        {inhalt}
        <p class="vw-klein vw-fusszeile">Monats-Export geht automatisch an <b>{esc(settings.get('time_export_email') or 'niemanden')}</b> ({esc(export_status)}) · Späteste Uhrzeit zum Eintragen: beim jeweiligen <a href="/admin/locations">Standort</a></p>

        <dialog class="vw-dialog" id="schichtNachtragen">
            <div class="vw-dialog-kopf"><h3>Schicht nachtragen</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/time/create" class="vw-formular">
                <input type="hidden" name="shift_count" value="1">
                <div class="vw-zwei">
                    <label>Person<select name="employee_name" required><option value="">bitte wählen</option>{option_html(aktive_namen, person_filter)}</select></label>
                    <label>Standort<select name="location_id" required>{''.join(f'<option value="{esc(l["id"])}">{esc(l["name"])}</option>' for l in locations)}</select></label>
                </div>
                <div class="vw-drei">
                    <label>Datum<input type="date" name="shift_date_0" value="{esc(heute_iso)}" required></label>
                    <label>Anfang<select name="shift_start_0" required>{zeit_optionen}</select></label>
                    <label>Ende<select name="shift_end_0" required>{zeit_optionen}</select></label>
                </div>
                <label>Hinweis (optional)<input name="shift_note_0"></label>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Eintragen</button></div>
            </form>
        </dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Zeiten", body)

    def show_employees(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        personen = get_time_employees(active_only=False)
        zeilen = "".join(f"""
            <tr class="{'' if p.get('active', True) else 'ist-aus'}">
                <td><input type="hidden" form="personenForm" name="employee_id_{i}" value="{esc(p.get('id', ''))}"><input form="personenForm" name="employee_name_{i}" value="{esc(p['name'])}" aria-label="Name"></td>
                <td><input form="personenForm" name="employee_hourly_wage_{i}" value="{esc(format_decimal(p.get('hourly_wage', 0)))}" inputmode="decimal" aria-label="Stundenlohn"></td>
                <td><input form="personenForm" name="employee_monthly_hours_{i}" value="{esc(format_decimal(p.get('monthly_hours', 0)))}" inputmode="decimal" aria-label="Soll-Stunden im Monat"></td>
                <td><select form="personenForm" name="employee_status_{i}" aria-label="Status">
                    <option value="aktiv" {'selected' if p.get('active', True) else ''}>arbeitet bei uns</option>
                    <option value="ausgeschieden" {'' if p.get('active', True) else 'selected'}>ausgeschieden</option>
                    <option value="loeschen">aus der Liste löschen</option>
                </select></td>
            </tr>""" for i, p in enumerate(personen))
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.team_kopf('personen', 'Wer hier steht, kann im Standort Zeiten eintragen und Aufgaben abhaken.')}
        <form id="personenForm" method="post" action="/admin/employees">
            <input type="hidden" name="employee_count" value="{len(personen)}">
            <div class="vw-tabelle-wrap"><table class="vw-tabelle">
                <tr><th>Name</th><th>Stundenlohn (€)</th><th>Soll-Stunden / Monat</th><th>Status</th></tr>
                {zeilen or '<tr><td colspan="4">Noch keine Personen.</td></tr>'}
                <tr class="summe"><td><input name="new_employee_name" placeholder="+ Neue Person: Name"></td><td><input name="new_employee_hourly_wage" inputmode="decimal" placeholder="z. B. 14,00"></td><td><input name="new_employee_monthly_hours" inputmode="decimal" placeholder="z. B. 80"></td><td></td></tr>
            </table></div>
            <div class="vw-knopfreihe"><button class="primary" type="submit" data-vw-confirm="Personenliste speichern?">Speichern</button></div>
        </form>
        <p class="vw-klein">„Ausgeschieden“ blendet die Person bei der Zeiterfassung aus – ihre Stunden bleiben erhalten. Leer gelassene Soll-Stunden bedeuten: kein Plus/Minus.</p>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Personen", body)

    def show_task_report(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        month = self.query_text(query, "month") or current_month()
        if not re.match(r"^\d{4}-\d{2}$", month):
            month = current_month()
        con = db()
        rows = con.execute(
            "SELECT location_id, item_id, completed_by, updated_at FROM cockpit_item_states WHERE item_type='task' AND state='done' AND completed_by IS NOT NULL AND TRIM(completed_by) != '' AND unternehmen_id=? ORDER BY updated_at DESC",
            (unternehmen_jetzt(),),
        ).fetchall()
        con.close()
        lookup = {}
        for location in get_locations():
            for task in normalize_cockpit_tasks(location.get("cockpit_tasks", [])):
                lookup[(location["id"], task["id"])] = (location["name"], task["title"])
        zeilen, zaehler = [], {}
        for row in rows:
            try:
                wann = datetime.strptime(row["updated_at"], "%d.%m.%Y %H:%M")
            except ValueError:
                continue
            if wann.strftime("%Y-%m") != month:
                continue
            ort, titel = lookup.get((row["location_id"], row["item_id"]), (row["location_id"], "Aufgabe"))
            zaehler[row["completed_by"]] = zaehler.get(row["completed_by"], 0) + 1
            zeilen.append(f'<tr><td>{esc(row["updated_at"])}</td><td>{esc(row["completed_by"])}</td><td>{esc(ort)}</td><td>{esc(titel)}</td></tr>')
        summe = "".join(f'<tr><td>{esc(p)}</td><td class="zahl">{n}</td></tr>' for p, n in sorted(zaehler.items(), key=lambda i: (-i[1], i[0].lower())))
        body = f"""
        {self.team_kopf('auswertung', 'Wer hat welche Tagesaufgaben abgehakt?')}
        <form method="get" action="/admin/task-report" class="vw-werkzeug"><input type="month" name="month" value="{esc(month)}" data-auto-submit aria-label="Monat"></form>
        <div class="vw-raster-2">
            <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Person</th><th class="zahl">Erledigt</th></tr>{summe or '<tr><td colspan="2">In diesem Monat nichts erledigt.</td></tr>'}</table></div>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Wann</th><th>Person</th><th>Standort</th><th>Aufgabe</th></tr>{''.join(zeilen) or '<tr><td colspan="4">Keine Einträge.</td></tr>'}</table></div>
        </div>
        <p class="vw-klein">Hinweis: Es zählt jeweils das letzte Abhaken einer Aufgabe – wird sie am nächsten Tag wieder abgehakt, ersetzt das den alten Eintrag.</p>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Auswertung", body)

    # ---------------------------------------------------------- Aufgaben & Aufträge
    AUFGABEN_ARTEN = [
        ("tagesaufgaben", "Tagesaufgaben", "cockpit_tasks"),
        ("auftraege", "Kundenaufträge", "cockpit_orders"),
        ("infos", "Infos", "cockpit_infos"),
        ("produktion", "Produktion", "production_jobs"),
    ]

    def show_aufgaben(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        locations = get_locations()
        produktion = [l for l in locations if is_production_location(l)]
        arten = [a for a in self.AUFGABEN_ARTEN if a[0] != "produktion" or produktion]
        art = self.query_text(query, "art") or "tagesaufgaben"
        if art not in [a[0] for a in arten]:
            art = "tagesaufgaben"
        schluessel = dict((a[0], a[2]) for a in arten)[art]
        standort = self.query_text(query, "standort")
        ziel_orte = produktion if art == "produktion" else locations
        zaehler = {a[0]: sum(len(self.aufgaben_liste(l, a[2])) for l in (produktion if a[0] == "produktion" else locations)) for a in arten}
        art_umschalter = '<div class="vw-umschalter">' + "".join(
            f'<a href="/admin/aufgaben?art={a[0]}"{AKTIV_ATTR if a[0] == art else ""}>{esc(a[1])} <small>{zaehler[a[0]]}</small></a>' for a in arten
        ) + "</div>"

        # Formular "Neu anlegen" im Fenster
        if len(ziel_orte) > 1:
            ort_haken = '<fieldset class="vw-feldgruppe"><legend>Für welche Standorte?</legend><div class="vw-schalter-raster">' + \
                '<label class="vw-schalter"><input type="checkbox" data-alle-standorte><span>Alle</span></label>' + "".join(
                    f'<label class="vw-schalter"><input type="checkbox" data-standort name="standort_{esc(l["id"])}" value="1" {"checked" if (l["id"] == standort or art == "tagesaufgaben") else ""}><span>{esc(l["name"])}</span></label>'
                    for l in ziel_orte) + "</div></fieldset>"
        else:
            ort_haken = "".join(f'<input type="hidden" name="standort_{esc(l["id"])}" value="1">' for l in ziel_orte)
        neu_titel = {"tagesaufgaben": "Neue Tagesaufgabe", "auftraege": "Neuer Kundenauftrag", "infos": "Neue Info", "produktion": "Neuer Produktionsauftrag"}[art]
        neu_dialog = f"""
        <dialog class="vw-dialog" id="neuEintrag" {'data-auto-oeffnen' if self.query_text(query, 'neu') else ''}>
            <div class="vw-dialog-kopf"><h3>{neu_titel}</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/aufgaben/neu" enctype="multipart/form-data" class="vw-formular">
                <input type="hidden" name="art" value="{art}">
                {self.aufgaben_felder(art, {})}
                {ort_haken}
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Anlegen</button></div>
            </form>
        </dialog>"""
        erklaerung = {
            "tagesaufgaben": "Diese Aufgaben erscheinen jeden Tag im Cockpit der Standorte und werden dort abgehakt. Über Nacht sind sie wieder offen.",
            "auftraege": "Kundenaufträge erscheinen im Cockpit. Wird ein Auftrag „abgeholt – Rechnung schreiben“ markiert, landet er unter Bestellungen › Rechnungsstellung.",
            "infos": "Infos sind Hinweise, die das Team im Cockpit liest – z. B. neue Preise oder Termine.",
            "produktion": "Produktionsaufträge erscheinen im Wochenplan der Produktion.",
        }[art]

        if art == "tagesaufgaben":
            inhalt = self.aufgaben_tabelle(locations)
            filter_chips = ""
        else:
            ort_chips = ""
            if len(ziel_orte) > 1:
                ort_chips = f'<a class="vw-chip" aria-pressed="{"false" if standort else "true"}" href="/admin/aufgaben?art={art}">Alle Standorte</a>' + "".join(
                    f'<a class="vw-chip" aria-pressed="{"true" if l["id"] == standort else "false"}" href="/admin/aufgaben?art={art}&standort={quote_plus(l["id"])}">{esc(l["name"])}</a>' for l in ziel_orte
                )
            filter_chips = f'<div class="vw-chips">{ort_chips}</div>' if ort_chips else ""
            bloecke = []
            for location in (l for l in ziel_orte if not standort or l["id"] == standort):
                eintraege = self.aufgaben_liste(location, schluessel)
                states = get_cockpit_state_details(location["id"])
                zeilen = [self.aufgaben_zeile(art, location, e, states) for e in eintraege]
                bloecke.append(f"""
                <section class="vw-aufgaben-ort">
                    <h3>{esc(location['name'])} <span class="vw-zahl">{len(eintraege)}</span></h3>
                    {''.join(zeilen) or '<p class="vw-leer">Hier ist noch nichts angelegt.</p>'}
                </section>""")
            inhalt = "".join(bloecke)
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.team_kopf('aufgaben', '', f'<button type="button" class="primary" data-dialog="neuEintrag">+ {neu_titel}</button>')}
        {art_umschalter}
        <p class="vw-klein">{esc(erklaerung)}</p>
        {filter_chips}
        {inhalt}
        {neu_dialog}
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Aufgaben & Aufträge", body)

    def aufgaben_gruppen(self, locations):
        """Tagesaufgaben gleichen Namens über alle Standorte zusammenfassen."""
        gruppen = {}
        for location in locations:
            for task in normalize_cockpit_tasks(location.get("cockpit_tasks", [])):
                key = normalize_text_key(task["title"])
                g = gruppen.setdefault(key, {"title": task["title"], "bild": "", "orte": {}})
                g["orte"][location["id"]] = task
                if task.get("image_filename") and not g["bild"]:
                    g["bild"] = task["image_filename"]
        return gruppen

    def aufgaben_tabelle(self, locations):
        gruppen = self.aufgaben_gruppen(locations)
        if not gruppen:
            return '<p class="vw-leer">Noch keine Tagesaufgaben. Lege oben rechts die erste an.</p>'
        states = {l["id"]: get_cockpit_state_details(l["id"]) for l in locations}
        kopf = "".join(f'<th class="mitte">{esc(l["name"])}</th>' for l in locations)
        zeilen, dialoge = [], []
        erledigt_heute = {l["id"]: [0, 0] for l in locations}
        for nr, (key, g) in enumerate(sorted(gruppen.items(), key=lambda i: i[1]["title"].lower())):
            zellen = []
            for l in locations:
                task = g["orte"].get(l["id"])
                if not task:
                    zellen.append('<td class="mitte"><span class="vw-strich">–</span></td>')
                    continue
                if not task.get("active", True):
                    zellen.append('<td class="mitte"><span class="vw-marke grau">pausiert</span></td>')
                    continue
                erledigt_heute[l["id"]][1] += 1
                info = states[l["id"]].get(("task", task["id"]), {})
                if info.get("state") == "done" and cockpit_state_is_from_today(info):
                    erledigt_heute[l["id"]][0] += 1
                    wer = esc(info.get("completed_by") or "")
                    zellen.append(f'<td class="mitte"><span class="vw-marke gruen">✓ {wer} {esc(info["updated_at"][-5:])}</span></td>')
                else:
                    zellen.append('<td class="mitte"><span class="vw-marke honig">offen</span></td>')
            bild = f'<img class="vw-mini-bild" src="/uploads/{esc(g["bild"])}" alt="" onerror="this.remove()">' if g["bild"] else ""
            zeilen.append(
                f'<tr><td><button type="button" class="vw-textknopf" data-dialog="gruppe-{nr}">{bild}<b>{esc(g["title"])}</b><span class="vw-stift">✎</span></button></td>{"".join(zellen)}</tr>'
            )
            haken = "".join(
                f'<label class="vw-schalter"><input type="checkbox" name="aktiv_{esc(l["id"])}" value="1" {"checked" if (g["orte"].get(l["id"]) or {}).get("active") else ""}><span>{esc(l["name"])}</span></label>'
                for l in locations
            )
            dialoge.append(f"""
            <dialog class="vw-dialog" id="gruppe-{nr}">
                <div class="vw-dialog-kopf"><h3>Tagesaufgabe</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
                <form method="post" action="/admin/aufgaben/gruppe" enctype="multipart/form-data" class="vw-formular">
                    <input type="hidden" name="schluessel" value="{esc(key)}">
                    <label>Aufgabe<input name="title" required value="{esc(g['title'])}"></label>
                    <fieldset class="vw-feldgruppe"><legend>Jeden Tag im Cockpit von</legend><div class="vw-schalter-raster">{haken}</div>
                    <p class="vw-klein">Abwählen pausiert die Aufgabe dort – sie bleibt gespeichert.</p></fieldset>
                    <label>Bild (optional){f'<img class="vw-vorschau" src="/uploads/{esc(g["bild"])}" alt="" onerror="this.remove()">' if g["bild"] else ''}<input type="file" name="image" accept="image/*"></label>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div>
                </form>
                <form method="post" action="/admin/aufgaben/gruppe-loeschen" class="vw-gefahrzone" data-vw-confirm="„{esc(g['title'])}“ bei allen Standorten löschen?">
                    <input type="hidden" name="schluessel" value="{esc(key)}"><span>Überall löschen</span><button class="danger" type="submit">Löschen</button>
                </form>
            </dialog>""")
        fuss = "".join(
            f'<td class="mitte"><b>{e} / {t}</b><span class="vw-balken"><span style="width:{round(100 * e / t) if t else 0}%"></span></span></td>'
            for e, t in (erledigt_heute[l["id"]] for l in locations)
        )
        return f"""
        <div class="vw-tabelle-wrap"><table class="vw-tabelle vw-matrix">
            <tr><th>Aufgabe <span class="vw-klein">– zum Ändern anklicken</span></th>{kopf}</tr>
            {''.join(zeilen)}
            <tr class="summe"><td>Heute erledigt</td>{fuss}</tr>
        </table></div>
        {''.join(dialoge)}"""

    def handle_aufgaben_gruppe(self, loeschen=False):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        key = self.form_value(form, "schluessel").strip()
        locations = get_locations()
        if loeschen:
            for l in locations:
                l["cockpit_tasks"] = [t for t in normalize_cockpit_tasks(l.get("cockpit_tasks", [])) if normalize_text_key(t["title"]) != key]
            save_locations(normalize_locations(locations))
            return self.redirect("/admin/aufgaben?msg=" + quote_plus("Aufgabe bei allen Standorten gelöscht."))
        titel = self.form_value(form, "title").strip()
        if not titel:
            return self.redirect("/admin/aufgaben?error=" + quote_plus("Bitte einen Namen für die Aufgabe eingeben."))
        bild = self.save_cockpit_image_upload(form, "image", "")
        for l in locations:
            tasks = normalize_cockpit_tasks(l.get("cockpit_tasks", []))
            an = bool(self.form_value(form, f"aktiv_{l['id']}"))
            treffer = [t for t in tasks if normalize_text_key(t["title"]) == key]
            if treffer:
                for t in treffer:
                    t["title"] = titel
                    t["active"] = an
                    if bild:
                        t["image_filename"] = bild
            elif an:
                tasks.append({"id": make_cockpit_item_id("task"), "title": titel, "template": False, "active": True, "image_filename": bild})
            l["cockpit_tasks"] = tasks
        save_locations(normalize_locations(locations))
        self.redirect("/admin/aufgaben?msg=" + quote_plus(f"„{titel}“ gespeichert."))

    def aufgaben_liste(self, location, schluessel):
        normalisierer = {
            "cockpit_tasks": normalize_cockpit_tasks,
            "cockpit_orders": normalize_cockpit_orders,
            "cockpit_infos": normalize_cockpit_infos,
            "production_jobs": normalize_production_jobs,
        }[schluessel]
        return normalisierer(location.get(schluessel, []))

    def aufgaben_felder(self, art, e):
        bild_feld = '<label>Bild (optional)<input type="file" name="image" accept="image/*"></label>'
        if art == "tagesaufgaben":
            return f'<label>Aufgabe *<input name="title" required value="{esc(e.get("title", ""))}" placeholder="z. B. Vitrine reinigen"></label>{bild_feld}'
        if art == "auftraege":
            return f"""<div class="vw-zwei"><label>Kunde / Auftrag *<input name="title" required value="{esc(e.get('title', ''))}" placeholder="z. B. Geburtstagstorte Müller"></label>
                <label>Abholung am<input type="date" name="pickup_date" value="{esc(e.get('pickup_date', ''))}"></label></div>
                <label>Was genau?<textarea name="note" rows="2" placeholder="z. B. Erdbeere, Schrift „Alles Gute“">{esc(e.get('note', ''))}</textarea></label>{bild_feld}"""
        if art == "infos":
            return f"""<label>Überschrift *<input name="title" required value="{esc(e.get('title', ''))}"></label>
                <label>Text<textarea name="text" rows="3">{esc(e.get('text', ''))}</textarea></label>{bild_feld}"""
        bereiche = "".join(f'<option value="{esc(k)}" {"selected" if k == e.get("section") else ""}>{esc(v)}</option>' for k, v in PRODUCTION_SECTIONS.items())
        return f"""<div class="vw-drei"><label>Bereich<select name="section">{bereiche}</select></label>
            <label>Kunde *<input name="customer_name" required value="{esc(e.get('customer_name') or e.get('title', ''))}"></label>
            <label>Fertig bis *<input type="date" name="due_date" required value="{esc(e.get('due_date', ''))}"></label></div>
            <label>Was wurde bestellt?<textarea name="order_text" rows="2">{esc(e.get('order_text', ''))}</textarea></label>
            <label>Hinweis<input name="note" value="{esc(e.get('note', ''))}"></label>{bild_feld}"""

    def aufgaben_zeile(self, art, location, e, states):
        typ = {"tagesaufgaben": "task", "auftraege": "order", "produktion": "production_job"}.get(art)
        info = states.get((typ, e["id"]), {}) if typ else {}
        zustand = info.get("state", "open")
        if not e.get("active", True):
            marke = '<span class="vw-marke grau">pausiert</span>'
        elif art == "tagesaufgaben":
            if zustand == "done" and cockpit_state_is_from_today(info):
                wer = f' von {esc(info["completed_by"])}' if info.get("completed_by") else ""
                marke = f'<span class="vw-marke gruen">✓ heute erledigt{wer} · {esc(info["updated_at"][-5:])}</span>'
            else:
                marke = '<span class="vw-marke honig">heute offen</span>'
        elif art == "auftraege":
            marke = {
                "paid_picked": '<span class="vw-marke gruen">bezahlt &amp; abgeholt</span>',
                "picked_invoice": '<span class="vw-marke rot">abgeholt – Rechnung offen</span>',
            }.get(zustand, '<span class="vw-marke blau">offen</span>')
        elif art == "produktion":
            marke = {"started": '<span class="vw-marke honig">in Arbeit</span>', "done": '<span class="vw-marke gruen">fertig</span>'}.get(zustand, '<span class="vw-marke blau">offen</span>')
        else:
            marke = '<span class="vw-marke gruen">sichtbar</span>'
        titel = e.get("title") or e.get("customer_name") or ""
        unter = []
        if e.get("pickup_date"):
            unter.append("Abholung " + format_iso_date(e["pickup_date"]))
        if e.get("due_date"):
            unter.append(PRODUCTION_SECTIONS.get(e.get("section"), "") + " · fertig bis " + format_iso_date(e["due_date"]))
        if e.get("note"):
            unter.append(e["note"])
        if e.get("text"):
            unter.append(e["text"][:120])
        bild = f'<img class="vw-mini-bild" src="/uploads/{esc(e["image_filename"])}" alt="" onerror="this.remove()">' if e.get("image_filename") else ""
        aktiv_auswahl = f"""<label>Im Cockpit<select name="active"><option value="1" {'selected' if e.get('active', True) else ''}>{'aktiv' if art == 'tagesaufgaben' else 'anzeigen'}</option><option value="0" {'' if e.get('active', True) else 'selected'}>pausiert</option></select></label>"""
        return f"""
        <details class="vw-aufgabe" id="a-{esc(e['id'])}">
            <summary>{bild}<span class="vw-aufgabe-text"><b>{esc(titel)}</b>{f'<small>{esc(" · ".join(unter))}</small>' if unter else ''}</span>{marke}</summary>
            <form method="post" action="/admin/aufgaben/speichern" enctype="multipart/form-data" class="vw-formular">
                <input type="hidden" name="art" value="{art}"><input type="hidden" name="location_id" value="{esc(location['id'])}"><input type="hidden" name="item_id" value="{esc(e['id'])}">
                {self.aufgaben_felder(art, e)}
                {aktiv_auswahl}
                <div class="vw-knopfreihe"><span class="vw-wachsen"></span>
                    <button class="primary" type="submit">Speichern</button>
                    <button class="danger" type="submit" formaction="/admin/aufgaben/loeschen" data-vw-confirm="„{esc(titel)}“ bei {esc(location['name'])} löschen?">Löschen</button>
                </div>
            </form>
        </details>"""

    def aufgaben_eintrag_aus_formular(self, form, art, alt=None):
        alt = alt or {}
        bild = self.save_cockpit_image_upload(form, "image", alt.get("image_filename", ""))
        aktiv = self.form_value(form, "active", "1") != "0"
        if art == "tagesaufgaben":
            return {"id": alt.get("id", ""), "title": self.form_value(form, "title").strip(), "template": bool(alt.get("template")), "active": aktiv, "image_filename": bild}
        if art == "auftraege":
            return {"id": alt.get("id", ""), "title": self.form_value(form, "title").strip(), "note": self.form_value(form, "note").strip(),
                    "pickup_date": self.form_value(form, "pickup_date").strip(), "active": aktiv, "image_filename": bild}
        if art == "infos":
            return {"id": alt.get("id", ""), "title": self.form_value(form, "title").strip(), "text": self.form_value(form, "text").strip(), "active": aktiv, "image_filename": bild}
        kunde = self.form_value(form, "customer_name").strip()
        return {"id": alt.get("id", ""), "section": self.form_value(form, "section").strip(), "title": kunde, "customer_name": kunde,
                "order_text": self.form_value(form, "order_text").strip(), "due_date": self.form_value(form, "due_date").strip(),
                "note": self.form_value(form, "note").strip(), "active": aktiv, "source": alt.get("source", "admin"), "image_filename": bild}

    def handle_aufgaben(self, aktion):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        art = self.form_value(form, "art").strip()
        arten = dict((a[0], a[2]) for a in self.AUFGABEN_ARTEN)
        if art not in arten:
            return self.redirect("/admin/aufgaben?error=" + quote_plus("Unbekannte Art."))
        schluessel = arten[art]
        locations = get_locations()
        zurueck = f"/admin/aufgaben?art={art}"
        if aktion == "neu":
            ziele = [l["id"] for l in locations if self.form_value(form, f"standort_{l['id']}")]
            if not ziele:
                return self.redirect(zurueck + "&neu=1&error=" + quote_plus("Bitte mindestens einen Standort ankreuzen."))
            eintrag = self.aufgaben_eintrag_aus_formular(form, art)
            if not (eintrag.get("title") or eintrag.get("note")):
                return self.redirect(zurueck + "&neu=1&error=" + quote_plus("Bitte einen Titel eingeben."))
            anzahl = 0
            for location in locations:
                if location["id"] in ziele:
                    neu = dict(eintrag)
                    neu["id"] = make_cockpit_item_id(art[:5])
                    location[schluessel] = list(self.aufgaben_liste(location, schluessel)) + [neu]
                    anzahl += 1
            save_locations(normalize_locations(locations))
            namen = ", ".join(l["name"] for l in locations if l["id"] in ziele)
            return self.redirect(zurueck + "&msg=" + quote_plus(f"Angelegt für {namen}."))
        location_id = self.form_value(form, "location_id").strip()
        item_id = self.form_value(form, "item_id").strip()
        for location in locations:
            if location["id"] != location_id:
                continue
            eintraege = list(self.aufgaben_liste(location, schluessel))
            for index, alt in enumerate(eintraege):
                if alt["id"] != item_id:
                    continue
                if aktion == "loeschen":
                    eintraege.pop(index)
                    text = "Gelöscht."
                else:
                    neu = self.aufgaben_eintrag_aus_formular(form, art, alt)
                    neu["id"] = alt["id"]
                    eintraege[index] = neu
                    text = "Gespeichert."
                location[schluessel] = eintraege
                save_locations(normalize_locations(locations))
                anker = "" if aktion == "loeschen" else f"#a-{item_id}"
                return self.redirect(zurueck + "&msg=" + quote_plus(text) + anker)
        self.redirect(zurueck + "&error=" + quote_plus("Eintrag wurde nicht gefunden – vielleicht schon gelöscht?"))

    # =================================================================
    #   Standorte – Liste und je Standort eine Seite mit Reitern
    # =================================================================
    STANDORT_REITER = [
        ("allgemein", "Allgemein"),
        ("sortiment", "Sortiment"),
        ("mindestbestand", "Mindestbestand"),
        ("zeiterfassung", "Zeiterfassung"),
    ]

    def show_locations(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        if self.query_text(query, "open_location"):
            return self.redirect("/admin/location?id=" + quote_plus(self.query_text(query, "open_location")))
        produkte = get_products(False)
        karten = []
        for l in get_locations():
            voll = bool(l.get("full_assortment"))
            sichtbar = len(produkte) if voll else sum(1 for p in produkte if l["id"] in product_visible_location_keys(p["visible_to"]))
            merkmale = [
                *(['<span class="vw-marke gruen">Vollsortiment</span>'] if voll else []),
                f'<span class="vw-marke blau">{esc(role_label(l.get("role", "standard")))}</span>',
                f'<span class="vw-marke {"gruen" if l.get("time_tracking_enabled") else "grau"}">Zeiterfassung {"an" if l.get("time_tracking_enabled") else "aus"}</span>',
            ]
            if l.get("min_stock_enabled"):
                merkmale.append('<span class="vw-marke honig">Mindestbestand</span>')
            if not l.get("password"):
                merkmale.append('<span class="vw-marke rot">ohne PIN</span>')
            karten.append(f"""
            <a class="vw-karte vw-standort-karte" href="/admin/location?id={quote_plus(l['id'])}">
                <span class="vw-karte-kopf"><h3>{esc(l['name'])}</h3><span class="vw-pfeil">›</span></span>
                <span class="vw-klein">{sichtbar} von {len(produkte)} Produkten sichtbar{(' · bestellt: ' + esc(l.get('contact_name'))) if l.get('contact_name') else ''}</span>
                <span class="vw-merkmale">{''.join(merkmale)}</span>
            </a>""")
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Standorte', 'Zugang, Sortiment, Mindestbestand und Zeiterfassung – je Standort an einem Platz.', '<a class="button" href="/admin/inventur">📋 Inventur</a><button type="button" class="primary" data-dialog="neuerStandort">+ Neuer Standort</button>')}
        <div class="vw-raster-3">{''.join(karten) or '<p class="vw-leer">Noch keine Standorte.</p>'}</div>
        <dialog class="vw-dialog" id="neuerStandort">
            <div class="vw-dialog-kopf"><h3>Neuer Standort</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/location/neu" class="vw-formular">
                <label>Name *<input name="name" required placeholder="z. B. Filiale Mölln"></label>
                <div class="vw-zwei"><label>Art<select name="role">{role_options('standard')}</select></label>
                <label>Passwort für den Zugang<input name="password" autocomplete="new-password" placeholder="ohne Passwort bleibt der Standort gesperrt"></label></div>
                <p class="vw-klein">Der neue Standort sieht zunächst alle Produkte. Das kannst du danach unter „Sortiment“ einschränken.</p>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Anlegen</button></div>
            </form>
        </dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Standorte", body)

    def show_location_detail(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        location = find_location(self.query_text(query, "id"))
        if not location:
            return self.redirect("/admin/locations?error=" + quote_plus("Standort wurde nicht gefunden."))
        tab = self.query_text(query, "tab") or "allgemein"
        if tab not in [t[0] for t in self.STANDORT_REITER]:
            tab = "allgemein"
        lid = quote_plus(location["id"])
        reiter = [(k, l, f"/admin/location?id={lid}&tab={k}") for k, l in self.STANDORT_REITER]
        kopf = admin_kopf(location["name"], esc(role_label(location.get("role", "standard"))), '<a class="button" href="/admin/locations">‹ Alle Standorte</a>', reiter, tab)
        versteckt = f'<input type="hidden" name="location_id" value="{esc(location["id"])}"><input type="hidden" name="tab" value="{tab}">'
        if tab == "allgemein":
            inhalt = f"""
            <section class="vw-karte vw-schmal">
                <form method="post" action="/admin/location/speichern" class="vw-formular">{versteckt}
                    <label>Name des Standorts *<input name="name" required value="{esc(location['name'])}"></label>
                    <div class="vw-zwei">
                        <label>Art<select name="role">{role_options(location.get('role', 'standard'))}</select></label>
                        <label>Wer bestellt hier? (optional)<input name="contact_name" value="{esc(location.get('contact_name', ''))}" placeholder="z. B. Lisa"></label>
                    </div>
                    <label>Passwort für den Zugang<span class="password-wrap"><input class="password-field" type="password" name="password" autocomplete="new-password" placeholder="{'leer = unverändert' if location.get('password') else 'noch keines gesetzt – Standort ist gesperrt'}"><button type="button" class="password-toggle">Anzeigen</button></span><small class="vw-klein">Wird verschlüsselt gespeichert und nicht mehr angezeigt. Ohne Passwort kommt niemand in diesen Standort.</small></label>
                    <p class="vw-klein">Mit dieser PIN meldet sich der Standort im Bestellbereich an.</p>
                    <label class="vw-schalter"><input type="checkbox" name="full_assortment" value="1" {'checked' if location.get('full_assortment') else ''}><span>Sieht immer das gesamte Sortiment</span></label>
                    <p class="vw-klein">Für die Herstellung sinnvoll: Der Standort sieht alle Produkte, auch jedes neu angelegte. Der Reiter „Sortiment“ entfällt dann.</p>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div>
                </form>
                <form method="post" action="/admin/location/loeschen" class="vw-gefahrzone" data-vw-confirm="Standort „{esc(location['name'])}“ wirklich löschen? Bestellungen und Zeiten bleiben gespeichert, aber der Standort kann sich nicht mehr anmelden.">
                    <input type="hidden" name="location_id" value="{esc(location['id'])}">
                    <span>Standort löschen</span><button class="danger" type="submit">Löschen</button>
                </form>
            </section>"""
        elif tab == "sortiment":
            inhalt = self.standort_sortiment_html(location)
        elif tab == "mindestbestand":
            produkte = get_products(False, sort="category")
            _con_s = db()
            _bezug_s = such.bezugsinfo(_con_s, unternehmen_jetzt())
            _con_s.close()
            optionen = '<option value="">Produkt wählen</option>' + "".join(such.artikel_option(p, _bezug_s) for p in produkte)
            eintraege = normalize_min_stock_items(location.get("min_stock_items", [])) or [{"product_id": "", "quantity": ""}]
            prefix = "min"
            def zeile(i, item):
                auswahl = optionen.replace(f'value="{item.get("product_id")}"', f'value="{item.get("product_id")}" selected', 1) if item.get("product_id") else optionen
                return (f'<div class="min-stock-row vw-mindest-zeile" data-min-stock-row><label>Produkt<select name="{prefix}_product_{i}">{auswahl}</select></label>'
                        f'<label>Mindestmenge<input type="number" name="{prefix}_qty_{i}" min="1" max="{MAX_ORDER_QUANTITY}" value="{esc(item.get("quantity", ""))}"></label>'
                        f'<button class="vw-leise min-stock-remove" type="button" aria-label="Zeile entfernen">×</button></div>')
            zeilen = "".join(zeile(i, it) for i, it in enumerate(eintraege))
            vorlage = zeile("__INDEX__", {}).replace(' selected', '')
            inhalt = f"""
            <section class="vw-karte">
                <form method="post" action="/admin/location/speichern" class="vw-formular">{versteckt}
                    <label class="vw-schalter"><input class="min-stock-toggle" type="checkbox" name="min_stock_enabled" value="1" data-target="vwMindestInhalt" {'checked' if location.get('min_stock_enabled') else ''}><span>Mindestbestand für {esc(location['name'])} benutzen</span></label>
                    <p class="vw-klein">Beim Bestellen erscheint dann ein Knopf „Mindestbestand in den Korb“ mit diesen Mengen als Vorschlag.</p>
                    <div id="vwMindestInhalt" {'hidden' if not location.get('min_stock_enabled') else ''}>
                        <input type="hidden" id="{prefix}_count" name="{prefix}_count" value="{len(eintraege)}">
                        <div id="{prefix}_rows" class="min-stock-rows" data-template-id="{prefix}_template" data-count-id="{prefix}_count">{zeilen}</div>
                        <template id="{prefix}_template">{vorlage}</template>
                        <button class="button add-min-stock-row" type="button" data-target="{prefix}_rows">+ Produkt</button>
                    </div>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div>
                </form>
            </section>"""
        else:
            ende = '<option value="">keine feste Grenze</option>' + option_html(time_options(), location.get("time_tracking_max_end", ""))
            inhalt = f"""
            <section class="vw-karte vw-schmal">
                <form method="post" action="/admin/location/speichern" class="vw-formular">{versteckt}
                    <label class="vw-schalter"><input type="checkbox" name="time_tracking_enabled" value="1" {'checked' if location.get('time_tracking_enabled') else ''}><span>Zeiterfassung an diesem Standort</span></label>
                    <label>Späteste Uhrzeit beim Eintragen<select name="time_tracking_max_end">{ende}</select></label>
                    <p class="vw-klein">Bis zu dieser Uhrzeit kann das Team ein Schichtende eintragen. Ohne Grenze gilt die aktuelle Uhrzeit.</p>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div>
                </form>
            </section>"""
        body = f"""{admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}{kopf}{inhalt}
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite(location["name"], body)

    def standort_sortiment_html(self, location):
        if location.get("full_assortment"):
            return f"""
        <section class="vw-karte vw-schmal">
            <p><b>{esc(location['name'])}</b> sieht immer das gesamte Sortiment – auch jedes Produkt, das später dazukommt.
            Deshalb gibt es hier nichts auszuwählen.</p>
            <p class="vw-klein">Umstellen kannst du das im Reiter „Allgemein“ mit dem Schalter „Sieht immer das gesamte Sortiment“.</p>
        </section>"""
        produkte = get_products(False, sort="category")
        lid = location["id"]
        sichtbar_ids = {str(p["id"]) for p in produkte if lid in product_visible_location_keys(p["visible_to"])}
        gruppen = sorted({c for p in produkte for c in product_categories(p)}, key=str.lower)
        gruppen_haken, bloecke = [], []
        for g in gruppen:
            in_gruppe = [p for p in produkte if product_has_category(p, g)]
            alle = bool(in_gruppe) and all(str(p["id"]) in sichtbar_ids for p in in_gruppe)
            an = sum(1 for p in in_gruppe if str(p["id"]) in sichtbar_ids)
            gruppen_haken.append(
                f'<label class="vw-schalter"><input class="visibility-category-toggle" type="checkbox" name="category_{esc(g)}" value="1" data-category="{esc(g)}" {"checked" if alle else ""}><span>{esc(g)} <small>{an}/{len(in_gruppe)}</small></span></label>'
            )
            haken = "".join(
                f'<label class="vw-haken-zeile vw-sicht-produkt" data-suche="{esc(" ".join([p["name"] or "", p["package_size"] or "", g, p["source"] or ""]))}">'
                f'<input class="visibility-product-check" type="checkbox" name="product_{p["id"]}" value="1" data-category="{esc(g)}" {"checked" if str(p["id"]) in sichtbar_ids else ""}> '
                f'<span class="vw-haken-text">{esc(p["name"])}</span> <small>{esc(p["package_size"])}</small></label>'
                for p in in_gruppe
            )
            bloecke.append(f'<details class="vw-aufklapp vw-sicht-gruppe"><summary>{esc(g)} <span class="vw-klein">{an} von {len(in_gruppe)} sichtbar</span></summary><div class="vw-haken-liste">{haken}</div></details>')
        return f"""
        <section class="vw-karte">
            <p>Welche Produkte sieht <b>{esc(location['name'])}</b> beim Bestellen? Aktuell: <b>{len(sichtbar_ids)} von {len(produkte)}</b>.</p>
            <form method="post" action="/admin/visibility" class="vw-formular">
                <input type="hidden" name="location_id" value="{esc(lid)}">
                <input type="hidden" name="zurueck" value="standort">
                <fieldset class="vw-feldgruppe"><legend>Ganze Warengruppen an/aus</legend><div class="vw-schalter-raster">{''.join(gruppen_haken)}</div></fieldset>
                <p class="vw-klein">Für einzelne Produkte die Gruppe aufklappen oder suchen:</p>
                {suchfeld("sichtSuche", "Produkt suchen – auch Teilwort, Zahl oder mit Tippfehler", ".vw-sicht-produkt", ".vw-sicht-gruppe",
                          einheit="Produkte", titel_wahl=".vw-haken-text", unter_wahl="small")}
                {''.join(bloecke)}
                <div class="vw-dialog-fuss vw-klebend"><button class="primary" type="submit">Sortiment speichern</button></div>
            </form>
        </section>"""

    def handle_location_speichern(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        lid = self.form_value(form, "location_id").strip()
        tab = self.form_value(form, "tab").strip()
        locations = get_locations()
        location = next((l for l in locations if l["id"] == lid), None)
        if not location:
            return self.redirect("/admin/locations?error=" + quote_plus("Standort wurde nicht gefunden."))
        if tab == "allgemein":
            name = self.form_value(form, "name").strip()
            if not name:
                return self.redirect(f"/admin/location?id={quote_plus(lid)}&error=" + quote_plus("Bitte einen Namen eingeben."))
            location["name"] = name
            location["role"] = self.form_value(form, "role", "standard").strip()
            location["contact_name"] = self.form_value(form, "contact_name").strip()
            location["password"] = standort_passwort_uebernehmen(
                self.form_value(form, "password"), location.get("password")
            )
            location["full_assortment"] = bool(self.form_value(form, "full_assortment"))
        elif tab == "mindestbestand":
            location["min_stock_enabled"] = bool(self.form_value(form, "min_stock_enabled"))
            location["min_stock_items"] = self.collect_min_stock_items(form, "min")
        elif tab == "zeiterfassung":
            location["time_tracking_enabled"] = bool(self.form_value(form, "time_tracking_enabled"))
            location["time_tracking_max_end"] = self.form_value(form, "time_tracking_max_end").strip()
        save_locations(normalize_locations(locations))
        self.redirect(f"/admin/location?id={quote_plus(lid)}&tab={quote_plus(tab)}&msg=" + quote_plus("Gespeichert."))

    def handle_location_neu(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        name = self.form_value(form, "name").strip()
        if not name:
            return self.redirect("/admin/locations?error=" + quote_plus("Bitte einen Namen eingeben."))
        locations = get_locations()
        locations.append({
            "id": make_location_id(name), "name": name, "role": self.form_value(form, "role", "standard").strip(),
            "contact_name": "",
            "password": standort_passwort_uebernehmen(self.form_value(form, "password")),
            "time_tracking_enabled": False, "time_tracking_max_end": "", "min_stock_enabled": False, "min_stock_items": [],
            "cockpit_tasks": [], "cockpit_orders": [], "cockpit_infos": [], "production_jobs": [],
        })
        normalized = normalize_locations(locations)
        save_locations(normalized)
        new_id = normalized[-1]["id"]
        apply_category_visibility_for_location(new_id, get_category_names(True))
        self.redirect(f"/admin/location?id={quote_plus(new_id)}&tab=sortiment&msg=" + quote_plus(f"„{name}“ angelegt. Wähle jetzt, welche Produkte der Standort sehen soll."))

    def handle_location_loeschen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        lid = self.form_value(form, "location_id").strip()
        locations = get_locations()
        rest = [l for l in locations if l["id"] != lid]
        if not rest:
            return self.redirect(f"/admin/location?id={quote_plus(lid)}&error=" + quote_plus("Der letzte Standort kann nicht gelöscht werden."))
        name = next((l["name"] for l in locations if l["id"] == lid), "")
        save_locations(normalize_locations(rest))
        self.redirect("/admin/locations?msg=" + quote_plus(f"Standort „{name}“ gelöscht."))

    # =================================================================
    #   Nachrichten im Chat-Stil
    # =================================================================
    def show_admin_messages(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        ort = self.query_text(query, "location")
        person = self.query_text(query, "recipient")
        explizit = bool(ort and person)
        threads = cockpit_message_threads()
        if not explizit and threads:
            ort, person = threads[0]["location_id"], threads[0]["recipient_name"]
        nachrichten = get_cockpit_messages(ort, person, mark_read_for="admin") if ort and person else []
        threads = cockpit_message_threads()
        liste = []
        for t in threads:
            aktiv = t["location_id"] == ort and normalize_text_key(t["recipient_name"]) == normalize_text_key(person)
            punkt = f'<i class="vw-punkt">{t["unread_admin"]}</i>' if t["unread_admin"] else ""
            liste.append(
                f'<a class="vw-faden {"ist-aktiv" if aktiv else ""} {"ist-neu" if t["unread_admin"] else ""}" href="/admin/messages?location={quote_plus(t["location_id"])}&recipient={quote_plus(t["recipient_name"])}">'
                f'<span class="vw-avatar">{esc((t["recipient_name"] or "?")[:1].upper())}</span>'
                f'<span class="vw-faden-text"><b>{esc(t["recipient_name"])} <small>· {esc(t["location_name"])}</small></b><small>{esc((t.get("last_message") or "")[:70])}</small></span>'
                f'<span class="vw-zeit">{esc(freundliches_datum(t["last_created_at"]))}{punkt}</span></a>'
            )
        verlauf = "".join(
            f'<div class="vw-blase {"eigen" if m["sender_role"] == "admin" else ""}"><p>{esc(m["message"])}</p><small>{"Du" if m["sender_role"] == "admin" else esc(m["sender_name"])} · {esc(freundliches_datum(m["created_at"]))}</small></div>'
            for m in nachrichten
        )
        ort_name = next((l["name"] for l in get_locations() if l["id"] == ort), ort)
        chat = '<p class="vw-leer">Wähle links ein Gespräch aus.</p>'
        if ort and person:
            chat = f"""
            <div class="vw-chat-kopf"><a class="vw-zurueck" href="/admin/messages" aria-label="Zur Liste">‹</a><span class="vw-avatar">{esc(person[:1].upper())}</span><span><b>{esc(person)}</b><small>{esc(ort_name)}</small></span></div>
            <div class="vw-chat-verlauf">{verlauf or '<p class="vw-leer">Noch keine Nachrichten.</p>'}</div>
            <form method="post" action="/admin/messages/reply" class="vw-chat-eingabe">
                <input type="hidden" name="location_id" value="{esc(ort)}"><input type="hidden" name="recipient_name" value="{esc(person)}">
                <textarea name="message" rows="2" required placeholder="Nachricht an {esc(person)} …" aria-label="Nachricht"></textarea>
                <button class="primary" type="submit">Senden</button>
            </form>"""
        orte = "".join(f'<option value="{esc(l["id"])}">{esc(l["name"])}</option>' for l in get_locations())
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Nachrichten', 'Mit dem Team an den Standorten schreiben.', '<button type="button" class="primary" data-dialog="neueNachricht">+ Neue Nachricht</button>')}
        <div class="vw-chat {'hat-auswahl' if explizit else ''}">
            <div class="vw-faeden">{''.join(liste) or '<p class="vw-leer">Noch keine Nachrichten.</p>'}</div>
            <div class="vw-chat-fenster">{chat}</div>
        </div>
        <dialog class="vw-dialog" id="neueNachricht">
            <div class="vw-dialog-kopf"><h3>Neue Nachricht</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/messages/reply" class="vw-formular">
                <div class="vw-zwei"><label>Standort<select name="location_id" required>{orte}</select></label>
                <label>An<select name="recipient_name" required>{option_html(get_time_employee_names(True))}</select></label></div>
                <label>Nachricht<textarea name="message" rows="4" required></textarea></label>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Senden</button></div>
            </form>
        </dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Nachrichten", body)

    # =================================================================
    #   Einstellungen
    # =================================================================
    def show_settings(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        s = load_settings()
        smtp = versand_bereit("tagesmail")
        push_an = push_is_configured()
        geraete = push_subscription_count(enabled_only=True)
        def adresse(key, label, hilfe):
            wert = s.get(key, "")
            warnung = '' if not wert or email_sieht_gueltig_aus(wert) else '<small class="vw-notiz">Diese Adresse sieht unvollständig aus.</small>'
            return f'<label>{label}<input type="email" name="{key}" value="{esc(wert)}">{warnung}<small class="vw-klein-block">{hilfe}</small></label>'
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Einstellungen')}
        <div class="vw-raster-2">
            <section class="vw-karte">
                <h3>E-Mail &amp; WhatsApp</h3>
                <form method="post" action="/admin/settings" class="vw-formular">
                    <p class="vw-klein">Tageszusammenfassung an <b>{esc(s.get('order_email_to') or 'niemanden')}</b> · Zeiten-Export an <b>{esc(s.get('time_export_email') or 'niemanden')}</b>.
                    Absender und Empfänger aller Mails stellen Sie unter <a href="/admin/mailkonten">Mailkonten</a> ein.</p>
                    <label>WhatsApp-Nummer<input name="whatsapp_number" value="{esc(s.get('whatsapp_number', ''))}"><small class="vw-klein-block">Für den WhatsApp-Knopf nach dem Bestellen.</small></label>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div>
                </form>
                <div class="vw-status {'ok' if smtp else 'warn'}">{'E-Mail-Versand ist eingerichtet.' if smtp else 'E-Mail-Versand ist auf dem Server nicht eingerichtet – es gehen keine Mails raus. Die Zugangsdaten deines Mail-Postfachs müssen einmalig auf dem Server hinterlegt werden.'}</div>
                <div class="vw-knopfreihe"><form method="post" action="/admin/settings/testmail"><button class="button" type="submit" {'disabled' if not smtp else ''}>Test-Mail an „Bestellungen“ senden</button></form>
                <form method="post" action="/admin/settings/tagesmail"><button class="button" type="submit" {'disabled' if not smtp else ''}>Zusammenfassung von gestern jetzt senden</button></form></div>
                <p class="vw-klein">Letzte Tages-Zusammenfassung: {esc(format_iso_date(s.get('tagesmail_zuletzt', '')) or 'noch keine')}</p>
            </section>
            <section class="vw-karte">
                <h3>Admin-PIN ändern</h3>
                <form method="post" action="/admin/settings" class="vw-formular">
                    <input type="hidden" name="change_admin_pin" value="1">
                    <label>Aktuelle PIN<span class="password-wrap"><input class="password-field" type="password" name="current_admin_pin" autocomplete="current-password" required><button type="button" class="password-toggle">Anzeigen</button></span></label>
                    <label>Neue PIN (mind. 4 Zeichen)<span class="password-wrap"><input class="password-field" type="password" name="new_admin_pin" autocomplete="new-password" minlength="4" required><button type="button" class="password-toggle">Anzeigen</button></span></label>
                    <label>Neue PIN wiederholen<span class="password-wrap"><input class="password-field" type="password" name="new_admin_pin_confirm" autocomplete="new-password" minlength="4" required><button type="button" class="password-toggle">Anzeigen</button></span></label>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">PIN ändern</button></div>
                </form>
            </section>
            <section class="vw-karte">
                <h3>Push-Nachrichten</h3>
                <p class="vw-klein">Push-Nachrichten gehören jetzt zu Ihrem persönlichen Konto: Sie wählen selbst, welche Meldungen auf welchem Gerät ankommen. Auf dem Sperrbildschirm steht nur ein neutraler Satz.</p>
                <div class="vw-status {'ok' if push_an else 'warn'}">{'Auf dem Server eingerichtet' if push_an else 'Auf dem Server noch nicht eingerichtet'} · {geraete} Gerät(e) angemeldet</div>
                <div class="vw-knopfreihe"><a class="button primary" href="/admin/benachrichtigungen/einstellungen">Meldungen und Geräte einrichten</a></div>
            </section>
            <section class="vw-karte">
                <h3>Sicherung</h3>
                <p class="vw-klein">Lädt alle Daten (Bestellungen, Zeiten, Produkte, Bilder, Einstellungen) als eine Zip-Datei herunter. Am Mac macht das auch dein Sicherungsprogramm auf dem Schreibtisch.</p>
                <div class="vw-knopfreihe"><a class="button primary" href="/admin/backup">Sicherung herunterladen</a></div>
                <p class="vw-klein">Datenordner auf dem Server: {esc(os.path.abspath(DATA_DIR))}</p>
            </section>
        </div>
        <div class="vw-knopfreihe"><a class="button" href="/admin/logout">Abmelden</a></div>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>
        """
        self.admin_seite("Einstellungen", body)

    def handle_tagesmail_jetzt(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        self.read_form()
        ok, text = tageszusammenfassung_senden((berlin_now() - timedelta(days=1)).date())
        self.redirect("/admin/settings?" + ("msg=" if ok else "error=") + quote_plus(text))

    def handle_test_mail(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        self.read_form()
        empfaenger = (load_settings().get("order_email_to") or "").strip()
        if not versand_bereit("tagesmail"):
            return self.redirect("/admin/settings?error=" + quote_plus("E-Mail-Versand ist auf dem Server nicht eingerichtet."))
        if not email_sieht_gueltig_aus(empfaenger):
            return self.redirect("/admin/settings?error=" + quote_plus("Bitte zuerst eine gültige Adresse für Bestellungen eintragen."))
        try:
            msg = EmailMessage()
            msg["Subject"] = "Test aus dem Bestellsystem Opa Peters"
            msg["To"] = empfaenger
            msg.set_content("Wenn du diese Mail liest, funktioniert der E-Mail-Versand des Bestellsystems.")
            mail_verschicken("tagesmail", msg)
        except Exception as exc:
            return self.redirect("/admin/settings?error=" + quote_plus(f"Test-Mail ging nicht raus: {exc}"))
        self.redirect("/admin/settings?msg=" + quote_plus(f"Test-Mail an {empfaenger} verschickt."))

    # =================================================================
    #   BUCHHALTUNG
    # =================================================================
    def bh_lauf_html(self):
        if bh.LAUF.get("laeuft"):
            return '<div class="vw-meldung ok bh-lauf" data-bh-lauf>Belege werden gerade abgeholt … Die Seite aktualisiert sich von selbst.</div>'
        return ""

    def bh_abholen_knopf(self, quelle_id=None, text="Jetzt Belege abholen", klasse="primary"):
        versteckt = f'<input type="hidden" name="quelle_id" value="{quelle_id}">' if quelle_id else ""
        return f'<form method="post" action="/admin/buchhaltung/abholen" class="vw-inline-form">{versteckt}<button class="{klasse}" type="submit" {"disabled" if bh.LAUF.get("laeuft") else ""}>⟳ {esc(text)}</button></form>'

    def bh_monat(self, query):
        monat = self.query_text(query, "monat")
        return monat if re.match(r"^\d{4}-\d{2}$", monat or "") else bh.jetzt().strftime("%Y-%m")

    def bh_monat_leiste(self, pfad, monat, extra=""):
        jahr, mon = int(monat[:4]), int(monat[5:])
        vorher = f"{jahr - (mon == 1)}-{12 if mon == 1 else mon - 1:02d}"
        nachher = f"{jahr + (mon == 12)}-{1 if mon == 12 else mon + 1:02d}"
        namen = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
        trenner = "&" if "?" in pfad else "?"
        return (f'<div class="vw-monat"><a class="button vw-rund" href="{pfad}{trenner}monat={vorher}{extra}" aria-label="Monat davor">‹</a>'
                f'<b>{namen[mon - 1]} {jahr}</b><a class="button vw-rund" href="{pfad}{trenner}monat={nachher}{extra}" aria-label="Monat danach">›</a></div>')

    def send_bytes(self, daten, content_type, dateiname="", inline=True):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Cache-Control", "no-store")
        if dateiname:
            art = "inline" if inline else "attachment"
            self.send_header("Content-Disposition", f"{art}; filename=\"{dateiname.encode('ascii', 'replace').decode()}\"; filename*=UTF-8''{quote(dateiname)}")
        self.end_headers()
        self.wfile.write(daten)

    # ---------------------------------------------------------- Übersicht
    def show_bh_status(self, query=None):
        if not self.is_admin():
            return self.send_json({"ok": False}, 403)
        return self.send_json({"laeuft": bool(bh.LAUF.get("laeuft")), "meldung": bh.LAUF.get("meldung", "")})

    def handle_bh_abholen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        qid = self.form_value(form, "quelle_id").strip()
        zurueck = "/admin/buchhaltung/einstellungen" if qid else "/admin/buchhaltung"
        if bh.alle_abholen(int(qid) if qid.isdigit() else None):
            return self.redirect(zurueck + "?msg=" + quote_plus("Abholen gestartet. Das dauert je nach Postfach ein paar Minuten."))
        self.redirect(zurueck + "?msg=" + quote_plus("Es läuft gerade schon ein Abholvorgang – dein Auftrag ist eingereiht und kommt direkt danach dran."))

    # ---------------------------------------------------------- Quellen
    def bh_quelle_formular(self, q=None):
        q = q or {}
        anbieter = "".join(
            f'<option value="{k}" data-host="{esc(v[1])}" data-port="{v[2]}" {"selected" if k == (q.get("anbieter") or "strato") else ""}>{esc(v[0])}</option>'
            for k, v in bh.ANBIETER.items()
        )
        richtung = "".join(
            f'<option value="{k}" {"selected" if k == (q.get("richtung") or "auto") else ""}>{v}</option>'
            for k, v in (("auto", "automatisch erkennen"), ("eingang", "nur Eingangsrechnungen"), ("ausgang", "nur Ausgangsrechnungen"))
        )
        start = q.get("start_datum") or (bh.jetzt().replace(day=1).date().isoformat())
        return f"""
            <input type="hidden" name="quelle_id" value="{q.get('id', '')}">
            <label>Name *<input name="name" required value="{esc(q.get('name', ''))}" placeholder="z. B. belege@opapeters.de oder Postfach info@"></label>
            <div class="vw-zwei">
                <label>Anbieter<select name="anbieter" data-bh-anbieter>{anbieter}</select></label>
                <label>Abholen ab<input type="date" name="start_datum" value="{esc(start)}"></label>
            </div>
            <div class="vw-zwei bh-host" {'hidden' if (q.get('anbieter') or 'strato') != 'andere' else ''}>
                <label>Server (IMAP)<input name="host" value="{esc(q.get('host', ''))}" placeholder="imap.beispiel.de"></label>
                <label>Port<input name="port" inputmode="numeric" value="{esc(q.get('port') or 993)}"></label>
            </div>
            <div class="vw-zwei">
                <label>E-Mail-Adresse / Benutzer *<input name="benutzer" required autocomplete="off" value="{esc(q.get('benutzer', ''))}"></label>
                <label>Passwort {'(leer lassen = unverändert)' if q.get('id') else '*'}<span class="password-wrap"><input class="password-field" type="password" name="passwort" autocomplete="new-password" {'required' if not q.get('id') else ''}><button type="button" class="password-toggle">Anzeigen</button></span></label>
            </div>
            <label>Ordner<input name="ordner" value="{esc(q.get('ordner') or '*')}"><small class="vw-klein-block"><b>*</b> = alle Ordner (Posteingang, Unterordner, Gesendet – ohne Papierkorb, Spam und Entwürfe). Nur bestimmte Ordner: Namen mit Komma, z. B. „INBOX, Rechnungen“. „Verbindung testen“ zeigt, welche Ordner durchsucht werden.</small></label>
            <div class="vw-zwei">
                <label>Was ist es?<select name="richtung">{richtung}</select></label>
                <label class="vw-schalter bh-schalter"><input type="checkbox" name="alles_ist_beleg" value="1" {'checked' if q.get('alles_ist_beleg') else ''}><span>Eigenes Belege-Postfach: jeder Anhang ist ein Beleg</span></label>
            </div>"""

    def bh_portal_formular(self, q=None):
        q = q or {}
        portale = "".join(f'<option value="{k}" {"selected" if k == (q.get("art") or "backring") else ""}>{esc(v["name"])}</option>' for k, v in bh.PORTALE.items())
        start = q.get("start_datum") or (bh.jetzt().replace(day=1).date().isoformat())
        ident = q.get("ordner") if q.get("ordner") not in (None, "*", "INBOX") else ""
        return f"""
            <input type="hidden" name="quelle_id" value="{q.get('id', '')}"><input type="hidden" name="portal" value="1">
            <div class="vw-zwei">
                <label>Portal<select name="portal_art">{portale}</select></label>
                <label>Rechnungen holen ab<input type="date" name="start_datum" value="{esc(start)}"></label>
            </div>
            <div class="vw-zwei">
                <label>Kundennummer *<input name="benutzer" required autocomplete="off" value="{esc(q.get('benutzer', ''))}"></label>
                <label>Ident (optional)<input name="ident" autocomplete="off" value="{esc(ident)}" placeholder="meist leer lassen"></label>
            </div>
            <label>Passwort {'(leer lassen = unverändert)' if q.get('id') else '*'}<span class="password-wrap"><input class="password-field" type="password" name="passwort" autocomplete="new-password" {'required' if not q.get('id') else ''}><button type="button" class="password-toggle">Anzeigen</button></span></label>
            <p class="vw-klein">Das System meldet sich jede Nacht im Portal an und lädt neue Rechnungen herunter (nur Rechnungen, keine Lieferscheine). Im Portal wird nichts verändert. Das Passwort wird verschlüsselt gespeichert.</p>"""

    def handle_bh_quelle(self, aktion):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        qid = self.form_value(form, "quelle_id").strip()
        zurueck = "/admin/buchhaltung/einstellungen"
        con = bh.db()
        try:
            if aktion == "speichern" and self.form_value(form, "portal"):
                art = self.form_value(form, "portal_art", "backring")
                if art not in bh.PORTALE:
                    return self.redirect(zurueck)
                werte = {
                    "name": f"{bh.PORTALE[art]['name']} Kundenportal", "anbieter": art, "host": bh.PORTALE[art]["basis"], "port": 443,
                    "benutzer": self.form_value(form, "benutzer").strip(), "ordner": self.form_value(form, "ident").strip(),
                    "alles_ist_beleg": 1, "richtung": "eingang", "start_datum": bh.datum_iso(self.form_value(form, "start_datum")),
                }
                if not werte["benutzer"]:
                    return self.redirect(zurueck + "?error=" + quote_plus("Bitte die Kundennummer eingeben."))
                passwort = self.form_value(form, "passwort")
                if qid.isdigit():
                    setze = ", ".join(f"{k}=?" for k in werte)
                    con.execute(f"UPDATE quellen SET {setze}, art=?, letzter_lauf='' WHERE id=?", (*werte.values(), art, int(qid)))
                    if passwort:
                        con.execute("UPDATE quellen SET geheim=?, letzter_fehler=0 WHERE id=?", (bh.verschluesseln(passwort), int(qid)))
                    neue_id = int(qid)
                else:
                    if not passwort:
                        return self.redirect(zurueck + "?error=" + quote_plus("Bitte das Passwort eingeben."))
                    neue_id = con.execute(
                        f"INSERT INTO quellen ({', '.join(werte)}, art, geheim, erstellt) VALUES ({', '.join('?' for _ in werte)}, ?, ?, ?)",
                        (*werte.values(), art, bh.verschluesseln(passwort), bh.jetzt_text())).lastrowid
                bh.protokolliere(con, "quelle", f"Portal {neue_id} gespeichert: {werte['name']}")
                con.commit()
                con.close()
                con = None
                ok, text = bh.quelle_testen(neue_id)
                if ok:
                    bh.alle_abholen(neue_id)
                return self.redirect(zurueck + ("?msg=" if ok else "?error=") + quote_plus(("Gespeichert. " if ok else "Gespeichert, aber: ") + text) + f"#q-{neue_id}")
            if aktion == "speichern":
                anbieter = self.form_value(form, "anbieter", "strato").strip()
                host, port = bh.ANBIETER.get(anbieter, ("", "", 993))[1:]
                if anbieter == "andere":
                    host = self.form_value(form, "host").strip()
                    port = int(self.form_value(form, "port", "993").strip() or 993)
                werte = {
                    "name": self.form_value(form, "name").strip()[:80], "anbieter": anbieter, "host": host, "port": port,
                    "benutzer": self.form_value(form, "benutzer").strip(), "ordner": self.form_value(form, "ordner", "INBOX").strip() or "INBOX",
                    "alles_ist_beleg": 1 if self.form_value(form, "alles_ist_beleg") else 0,
                    "richtung": self.form_value(form, "richtung", "auto"), "start_datum": bh.datum_iso(self.form_value(form, "start_datum")),
                }
                if not werte["name"] or not werte["benutzer"] or not werte["host"]:
                    return self.redirect(zurueck + "?error=" + quote_plus("Bitte Name, Benutzer und Server ausfüllen."))
                passwort = self.form_value(form, "passwort")
                if qid.isdigit():
                    setze = ", ".join(f"{k}=?" for k in werte)
                    con.execute(f"UPDATE quellen SET {setze}, letzter_lauf='' WHERE id=?", (*werte.values(), int(qid)))
                    if passwort:
                        con.execute("UPDATE quellen SET geheim=?, letzter_fehler=0 WHERE id=?", (bh.verschluesseln(passwort), int(qid)))
                    neue_id = int(qid)
                else:
                    if not passwort:
                        return self.redirect(zurueck + "?error=" + quote_plus("Bitte das Passwort eingeben."))
                    neue_id = con.execute(
                        f"INSERT INTO quellen ({', '.join(werte)}, art, geheim, erstellt) VALUES ({', '.join('?' for _ in werte)}, 'imap', ?, ?)",
                        (*werte.values(), bh.verschluesseln(passwort), bh.jetzt_text())).lastrowid
                bh.protokolliere(con, "quelle", f"Quelle {neue_id} gespeichert: {werte['name']}")
                con.commit()
                con.close()
                con = None
                ok, text = bh.quelle_testen(neue_id)
                return self.redirect(zurueck + ("?msg=" if ok else "?error=") + quote_plus(("Gespeichert. " if ok else "Gespeichert, aber: ") + text) + f"#q-{neue_id}")
            if not qid.isdigit():
                return self.redirect(zurueck)
            if aktion == "testen":
                con.close()
                con = None
                ok, text = bh.quelle_testen(int(qid))
                return self.redirect(zurueck + ("?msg=" if ok else "?error=") + quote_plus(text) + f"#q-{qid}")
            if aktion == "aktiv":
                con.execute("UPDATE quellen SET aktiv = 1 - aktiv WHERE id=?", (int(qid),))
                con.commit()
                return self.redirect(zurueck + f"#q-{qid}")
            if aktion == "loeschen":
                con.execute("DELETE FROM quellen WHERE id=?", (int(qid),))
                bh.protokolliere(con, "quelle", f"Quelle {qid} entfernt")
                con.commit()
                return self.redirect(zurueck + "?msg=" + quote_plus("Quelle entfernt. Die gefundenen Belege bleiben erhalten."))
        finally:
            if con:
                con.close()
        self.redirect(zurueck)

    def handle_bh_einstellungen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        con = bh.db()
        bh.setze_einstellung(con, "eigene_namen", self.form_value(form, "eigene_namen").strip())
        bh.setze_einstellung(con, "eigene_domains", self.form_value(form, "eigene_domains").strip().replace("@", ""))
        for feld in ("belege_adresse", "erinnerung_an"):
            if feld not in form:              # erinnerung_an wird seit „Mailkonten“ dort gepflegt
                continue
            wert = self.form_value(form, feld).strip()
            bh.setze_einstellung(con, feld, wert if email_sieht_gueltig_aus(wert) else "")
        con.commit()
        con.close()
        self.redirect("/admin/buchhaltung/einstellungen?msg=" + quote_plus("Gespeichert."))

    # ---------------------------------------------------------- Belege
    def bh_upload_dialog(self, buchung_id=""):
        return f"""
        <dialog class="vw-dialog" id="belegHochladen">
            <div class="vw-dialog-kopf"><h3>Beleg hochladen</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/buchhaltung/beleg/upload" enctype="multipart/form-data" class="vw-formular" data-bh-upload>
                <input type="hidden" name="buchung_id" value="{buchung_id}">
                <label>PDF, XML oder Foto (mehrere möglich)<input type="file" name="datei" accept=".pdf,.xml,image/*" multiple></label>
                <label>Oder mit dem Handy fotografieren<input type="file" name="foto" accept="image/*" capture="environment"></label>
                <div class="vw-zwei"><label>Art<select name="art"><option value="">automatisch</option><option value="ER">Eingangsrechnung</option><option value="AR">Ausgangsrechnung</option><option value="GS">Gutschrift</option></select></label>
                <label class="vw-schalter bh-schalter"><input type="checkbox" name="bar" value="1"><span>Bar bezahlt (steht auf keinem Kontoauszug)</span></label></div>
                <p class="vw-klein" data-bh-upload-status></p>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Hochladen</button></div>
            </form>
        </dialog>"""

    def show_bh_beleg(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        bid = self.query_text(query, "id")
        con = bh.db()
        b = con.execute("SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None
        if not b:
            con.close()
            return self.send_html(b'<p class="vw-leer">Beleg nicht gefunden.</p>', 404)
        buchungen = con.execute("SELECT bu.* FROM zuordnung z JOIN buchungen bu ON bu.id=z.buchung_id WHERE z.beleg_id=?", (b["id"],)).fetchall()
        con.close()
        if b["datei"]:
            ist_bild = (b["mime"] or "").startswith("image/") or b["datei"].lower().endswith((".jpg", ".jpeg", ".png", ".heic", ".webp"))
            if ist_bild:
                vorschau = f'<img class="bh-vorschau-bild" src="/admin/buchhaltung/datei?id={b["id"]}" alt="Beleg">'
            elif b["datei"].lower().endswith(".xml"):
                vorschau = '<p class="vw-klein">Reine E-Rechnung (XML) – die Angaben unten wurden daraus gelesen.</p>'
            else:
                vorschau = f'<iframe class="bh-vorschau" src="/admin/buchhaltung/datei?id={b["id"]}" title="Beleg"></iframe>'
            vorschau += f'<p class="vw-klein"><a href="/admin/buchhaltung/datei?id={b["id"]}" target="_blank" rel="noopener">In neuem Fenster öffnen</a>{" · <a href=/admin/buchhaltung/datei?id=" + str(b["id"]) + "&xml=1>E-Rechnung (XML)</a>" if b["xml_datei"] else ""} · Dateiname im Export: <code>{esc(bh.beleg_dateiname(b))}</code></p>'
        else:
            vorschau = f'<div class="vw-status warn">Diese Rechnung liegt nur im Kundenportal. <a href="{esc(b["portal_link"])}" target="_blank" rel="noopener">Portal öffnen</a>, PDF herunterladen und hier hochladen – dann ersetzt es diesen Hinweis.</div>'
        absender = parseaddr(b["mail_von"] or "")[1]
        frage = ""
        if b["status"] == "unsicher":
            frage = f"""
        <form method="post" action="/admin/buchhaltung/beleg/urteil" class="bh-frage">
            <input type="hidden" name="id" value="{b['id']}">
            <b>Ist das eine Rechnung?</b><small>{esc(b['notiz'] or '')}</small>
            {f'<label class="vw-schalter bh-schalter"><input type="checkbox" name="ganzer_absender" value="1"><span>Gilt für alles von {esc(absender)}</span></label>' if absender else ''}
            <div class="vw-knopfreihe"><button class="primary" type="submit" name="urteil" value="ja">Ja, Rechnung</button>
                <button class="button" type="submit" name="urteil" value="nein">Keine Rechnung</button></div>
        </form>"""
        herkunft = f'{esc(b["quelle"])}' + (f' · Mail von {esc(b["mail_von"])} „{esc(b["mail_betreff"])}“ ({esc(b["mail_datum"])})' if b["mail_von"] else "")
        arten = "".join(f'<option value="{k}" {"selected" if b["art"] == k else ""}>{v}</option>' for k, v in bh.ARTEN.items())
        zuord = "".join(f'<li>{esc(bh.datum_de(bu["datum"]))} · {esc(bh.betrag_text(bu["betrag"]))} · {esc(bu["gegenpartei"])}</li>' for bu in buchungen)
        betrag = "" if b["betrag"] is None else bh.betrag_text(b["betrag"], "EUR").replace(" €", "")
        portal_upload = ""
        if b["status"] == "portal":
            portal_upload = f"""<form method="post" action="/admin/buchhaltung/beleg/upload" enctype="multipart/form-data" class="vw-knopfreihe">
                <input type="hidden" name="ersetzt" value="{b['id']}"><input type="file" name="datei" accept=".pdf,.xml,image/*" required><button class="primary" type="submit">PDF hochladen</button></form>"""
        html_text = f"""
        <div class="vw-dialog-kopf"><h3>{esc(b['lieferant'] or 'Beleg')}</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
        {frage}<div class="bh-vorschau-wrap">{vorschau}{portal_upload}</div>
        <form method="post" action="/admin/buchhaltung/beleg/speichern" class="vw-formular">
            <input type="hidden" name="id" value="{b['id']}">
            <div class="vw-zwei"><label>Art<select name="art">{arten}</select></label><label>Lieferant / Kunde<input name="lieferant" value="{esc(b['lieferant'])}"></label></div>
            <div class="vw-drei"><label>Rechnungsdatum<input type="date" name="datum" value="{esc(b['datum'])}"></label>
                <label>Rechnungsnummer<input name="rechnungsnr" value="{esc(b['rechnungsnr'])}"></label>
                <label>Betrag brutto (€)<input name="betrag" inputmode="decimal" value="{esc(betrag)}" placeholder="z. B. 412,35"></label></div>
            <div class="vw-zwei"><label class="vw-schalter bh-schalter"><input type="checkbox" name="bar" value="1" {'checked' if b['bar'] else ''}><span>Bar bezahlt</span></label>
                <label class="vw-schalter bh-schalter"><input type="checkbox" name="dauer" value="1" {'checked' if b['dauer'] else ''} data-bh-dauer><span>Dauerbeleg (Vertrag, jeden Monat)</span></label></div>
            <label class="bh-dauer-muster" {'hidden' if not b['dauer'] else ''}>Erkennen an diesem Text auf dem Kontoauszug<input name="dauer_muster" value="{esc(b['dauer_muster'])}" placeholder="z. B. Miete Lager Schwarzenbek"></label>
            <label>Notiz<input name="notiz" value="{esc(b['notiz'])}"></label>
            <p class="vw-klein">Herkunft: {herkunft}{'<br>Zugeordnet zu: <ul>' + zuord + '</ul>' if zuord else ''}</p>
            <div class="vw-dialog-fuss"><button class="primary" type="submit" name="status" value="geprueft">Speichern &amp; geprüft</button></div>
        </form>
        <form method="post" action="/admin/buchhaltung/beleg/speichern" class="vw-gefahrzone">
            <input type="hidden" name="id" value="{b['id']}">
            <span>{'Keine Rechnung (z. B. BWA, Werbung, AGB)' if b['status'] not in ('ignoriert', 'doppelt') else 'Aussortiert – wieder aufnehmen?'}
                {f'<label class="vw-schalter bh-schalter"><input type="checkbox" name="ganzer_absender" value="1"><span>Alles von {esc(absender)} künftig überspringen</span></label>' if absender and b['status'] not in ('ignoriert', 'doppelt') else ''}</span>
            <button class="{'danger' if b['status'] not in ('ignoriert', 'doppelt') else 'button'}" type="submit" name="status" value="{'ignoriert' if b['status'] not in ('ignoriert', 'doppelt') else 'neu'}">{'Aussortieren' if b['status'] not in ('ignoriert', 'doppelt') else 'Wieder aufnehmen'}</button>
        </form>"""
        if self.query_text(query, "embed"):
            return self.send_html(html_text.encode("utf-8"))
        body = f'{self.bh_kopf("belege")}<section class="vw-karte vw-schmal">{html_text}</section><script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>'
        self.admin_seite("Beleg", body)

    def show_bh_datei(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        bid = self.query_text(query, "id")
        con = bh.db()
        b = con.execute("SELECT * FROM belege WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None
        con.close()
        if not b:
            return self.send_error(404)
        xml = bool(self.query_text(query, "xml"))
        pfad = bh.beleg_pfad(b, xml=xml)
        if not pfad or not os.path.exists(pfad):
            return self.send_error(404)
        endung = os.path.splitext(pfad)[1].lower()
        typ = {".pdf": "application/pdf", ".xml": "application/xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".heic": "image/heic"}.get(endung, "application/octet-stream")
        with open(pfad, "rb") as f:
            daten = f.read()
        self.send_bytes(daten, typ, bh.beleg_dateiname(b, endung), inline=True)

    def bh_upload_verarbeiten(self, form, quelle="Upload Verwaltung", vorgaben=None):
        dateien = [v for k, v in form.items() if k in ("datei", "foto") and isinstance(v, UploadedFile) and v.content]
        ids = []
        for datei in dateien:
            if len(datei.content) > 11 * 1024 * 1024:
                continue
            name = datei.filename or "beleg.pdf"
            endung = os.path.splitext(name)[1].lower()
            mime = {".pdf": "application/pdf", ".xml": "application/xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".heic": "image/heic", ".webp": "image/webp"}.get(endung, "")
            if not mime:
                continue
            beleg_id, neu, _ = bh.beleg_anlegen(datei.content, name, mime, quelle, None, None, "auto", True, vorgaben={**(vorgaben or {}), "ohne_pruefung": True})
            if beleg_id:
                ids.append((beleg_id, neu))
        return ids

    def handle_bh_beleg_upload(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        vorgaben = {"bar": bool(self.form_value(form, "bar"))}
        if self.form_value(form, "art") in bh.ARTEN:
            vorgaben["art"] = self.form_value(form, "art")
        ids = self.bh_upload_verarbeiten(form, vorgaben=vorgaben)
        ist_fetch = self.headers.get("X-Requested-With") == "fetch"
        if not ids:
            if ist_fetch:
                return self.send_json({"ok": False, "fehler": "Datei nicht erkannt (erlaubt: PDF, XML, Foto)."}, 400)
            return self.redirect("/admin/buchhaltung/belege?error=" + quote_plus("Keine passende Datei gefunden (PDF, XML oder Foto)."))
        ersetzt = self.form_value(form, "ersetzt").strip()
        if ersetzt.isdigit():
            alt = bh.db().execute("SELECT * FROM belege WHERE id=?", (int(ersetzt),)).fetchone()
            if alt and alt["status"] == "portal":
                bh.beleg_aendern(int(ersetzt), {"status": "ignoriert", "notiz": f"ersetzt durch Beleg {ids[0][0]}"})
                bh.beleg_aendern(ids[0][0], {"lieferant": alt["lieferant"]} if alt["lieferant"] else {})
        buchung_id = self.form_value(form, "buchung_id").strip()
        if buchung_id.isdigit():
            bh.zuordnen(int(buchung_id), [i for i, _ in ids])
        else:
            bh.abgleichen()
        if ist_fetch:
            return self.send_json({"ok": True, "ids": [i for i, _ in ids], "neu": sum(1 for _, n in ids if n)})
        neu = sum(1 for _, n in ids if n)
        text = f"{neu} Beleg(e) hochgeladen." + ("" if neu == len(ids) else f" {len(ids) - neu} gab es schon.")
        if buchung_id.isdigit():
            return self.redirect(self.bh_zurueck_bank() + "msg=" + quote_plus(text + " Und zugeordnet."))
        self.redirect("/admin/buchhaltung/belege?filter=neu&msg=" + quote_plus(text) + f"#b-{ids[0][0]}")

    def handle_bh_beleg_speichern(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        bid = self.form_value(form, "id").strip()
        if not bid.isdigit():
            return self.redirect("/admin/buchhaltung/belege")
        felder = {"status": self.form_value(form, "status") or "geprueft"}
        if "art" in form:
            betrag = self.form_value(form, "betrag").strip()
            felder.update({
                "art": self.form_value(form, "art") if self.form_value(form, "art") in bh.ARTEN else "ER",
                "lieferant": self.form_value(form, "lieferant").strip()[:80],
                "rechnungsnr": self.form_value(form, "rechnungsnr").strip()[:60],
                "datum": bh.datum_iso(self.form_value(form, "datum")),
                "betrag": bh.cent(betrag) if betrag else None,
                "bar": 1 if self.form_value(form, "bar") else 0,
                "dauer": 1 if self.form_value(form, "dauer") else 0,
                "dauer_muster": self.form_value(form, "dauer_muster").strip()[:120],
                "notiz": self.form_value(form, "notiz").strip()[:300],
            })
        con = bh.db()
        vorher = con.execute("SELECT status FROM belege WHERE id=?", (int(bid),)).fetchone()
        con.close()
        bh.beleg_aendern(int(bid), felder)
        ganz = bool(self.form_value(form, "ganzer_absender"))
        if felder["status"] == "ignoriert":
            bh.lernen(int(bid), "nein", ganz)
        elif vorher and vorher["status"] in ("ignoriert", "unsicher"):
            bh.lernen(int(bid), "ja")
        bh.abgleichen()
        text = ("Aussortiert. Ähnliche Dokumente werden künftig übersprungen." if felder["status"] == "ignoriert" else "Gespeichert.")
        self.redirect("/admin/buchhaltung/belege?filter=neu&msg=" + quote_plus(text))

    def handle_bh_beleg_urteil(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        bid = self.form_value(form, "id").strip()
        urteil = self.form_value(form, "urteil")
        if not bid.isdigit() or urteil not in ("ja", "nein"):
            return self.redirect("/admin/buchhaltung/belege")
        bh.beleg_aendern(int(bid), {"status": "neu" if urteil == "ja" else "ignoriert", "notiz": "" if urteil == "ja" else "Keine Rechnung (von dir aussortiert)"})
        bh.lernen(int(bid), urteil, bool(self.form_value(form, "ganzer_absender")))
        bh.abgleichen()
        text = "Als Rechnung übernommen." if urteil == "ja" else "Aussortiert."
        self.redirect("/admin/buchhaltung/belege?msg=" + quote_plus(text + " Gemerkt für ähnliche Dokumente."))

    def handle_bh_erkennung(self, aktion):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        if aktion == "neu-pruefen":
            e = bh.belege_neu_pruefen()
            return self.redirect("/admin/buchhaltung/belege?msg=" + quote_plus(
                f"{e['geprueft']} Belege neu geprüft: {e['aussortiert']} aussortiert, {e['unsicher']} zum Ansehen markiert."))
        if aktion == "regel-loeschen":
            con = bh.db()
            con.execute("DELETE FROM gelernt WHERE absender=? AND titel=?", (self.form_value(form, "absender"), self.form_value(form, "titel")))
            con.commit()
            con.close()
            return self.redirect("/admin/buchhaltung/einstellungen?msg=" + quote_plus("Gelernte Regel entfernt.") + "#gelernt")
        self.redirect("/admin/buchhaltung/einstellungen")

    # ---------------------------------------------------------- Kontoauszüge & Abgleich
    def show_bh_buchung(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        bid = self.query_text(query, "id")
        suche = self.query_text(query, "suche")
        con = bh.db()
        bu = con.execute("SELECT * FROM buchungen WHERE id=?", (bid,)).fetchone() if bid.isdigit() else None
        if not bu:
            con.close()
            return self.send_html(b'<p class="vw-leer">Buchung nicht gefunden.</p>', 404)
        belege = con.execute("SELECT b.* FROM zuordnung z JOIN belege b ON b.id=z.beleg_id WHERE z.buchung_id=?", (bu["id"],)).fetchall()
        kand = bh.kandidaten(con, bu, limit=10, suche=suche,
                             passt=(lambda text: suche_passt(text, suche)) if suche else None)
        konto = con.execute("SELECT name FROM konten WHERE id=?", (bu["konto_id"],)).fetchone()
        con.close()
        monat = (bu["datum"] or "")[:7]
        zugeordnet = "".join(
            f'<li><a href="/admin/buchhaltung/datei?id={b["id"]}" target="_blank" rel="noopener" data-bh-ansehen="{b["id"]}">{esc(bh.beleg_dateiname(b))}</a>'
            f'<form method="post" action="/admin/buchhaltung/buchung/loesen" class="vw-inline-form"><input type="hidden" name="buchung_id" value="{bu["id"]}"><input type="hidden" name="beleg_id" value="{b["id"]}"><input type="hidden" name="monat" value="{monat}"><button class="vw-leise" type="submit">lösen</button></form></li>'
            for b in belege
        )
        kand_html = "".join(
            f'<div class="bh-kandidat-zeile">'
            f'<button type="button" class="bh-kandidat-bild" data-bh-ansehen="{b["id"]}" aria-label="Dokument ansehen">'
            + (f'<img src="/admin/buchhaltung/vorschau?id={b["id"]}" alt="" loading="lazy">' if not (b["datei"] or "").endswith(".xml") else '<span>XML</span>')
            + f'</button>'
            f'<label class="bh-kandidat"><input type="checkbox" name="beleg_{b["id"]}" value="1"><span><b>{esc(b["lieferant"] or "Unbekannt")}</b> · {esc(bh.betrag_text(b["betrag"], b["waehrung"])) if b["betrag"] is not None else "Betrag unbekannt"}<small>{esc(bh.datum_de(b["datum"]))} · {esc(b["rechnungsnr"] or "ohne Nr.")} · {esc(bh.ARTEN.get(b["art"], ""))}</small></span>'
            + (f'<span class="vw-marke {"gruen" if p >= 80 else "honig"}">{"passt gut" if p >= 80 else "möglich"}</span>' if p >= 40 else "") + '</label>'
            f'<button type="button" class="button bh-klein" data-bh-ansehen="{b["id"]}">Ansehen</button></div>'
            for p, b in kand
        )
        vorschlag_muster = (bu["gegenpartei"] or "").strip()[:60]
        html_text = f"""
        <div class="vw-dialog-kopf"><h3>{esc(bh.betrag_text(bu['betrag']))}</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
        <div class="bh-buchung-info">
            <p><b>{esc(bu['gegenpartei'] or '–')}</b><br><span class="vw-klein">{esc(bh.datum_de(bu['datum']))} · {esc(konto['name'] if konto else '')}{(' · IBAN ' + esc(bu['iban_gegen'])) if bu['iban_gegen'] else ''}</span></p>
            <p class="vw-klein">{esc(bu['zweck'])}</p>
        </div>
        {f'<h4 class="vw-zwischentitel">Zugeordnete Belege</h4><ul class="bh-zugeordnet">{zugeordnet}</ul>' if zugeordnet else ''}
        <h4 class="vw-zwischentitel">Passenden Beleg wählen</h4>
        <form method="get" action="/admin/buchhaltung/buchung" class="vw-inline-form bh-suche" data-bh-suche><input type="hidden" name="id" value="{bu['id']}"><input type="hidden" name="embed" value="1">
            <input name="suche" value="{esc(suche)}" placeholder="Lieferant, Nummer oder Betrag suchen …" class="vw-wachsen"><button class="button" type="submit">Suchen</button></form>
        <form method="post" action="/admin/buchhaltung/buchung/zuordnen" class="vw-formular">
            <input type="hidden" name="buchung_id" value="{bu['id']}"><input type="hidden" name="monat" value="{monat}">
            <div class="bh-kandidaten">{kand_html or '<p class="vw-leer">Kein passender Beleg gefunden. Suche oben nach einem anderen oder lade ihn hoch.</p>'}</div>
            <p class="vw-klein">Mehrere ankreuzen, wenn eine Überweisung mehrere Rechnungen bezahlt.</p>
            <div class="vw-knopfreihe"><button class="primary" type="submit">Ausgewählte zuordnen</button>
                <button type="button" class="button" data-dialog="belegHochladen" data-bh-fuer-buchung="{bu['id']}">Beleg hochladen</button></div>
        </form>
        <h4 class="vw-zwischentitel">Oder: kein Beleg nötig</h4>
        <form method="post" action="/admin/buchhaltung/buchung/kein-beleg" class="vw-formular">
            <input type="hidden" name="buchung_id" value="{bu['id']}"><input type="hidden" name="monat" value="{monat}">
            <label class="vw-schalter bh-schalter"><input type="checkbox" name="immer" value="1" data-bh-immer><span>Immer bei diesem Empfänger (Regel anlegen)</span></label>
            <label class="bh-regel-muster" hidden>Erkennen an<input name="muster" value="{esc(vorschlag_muster)}"></label>
            <div class="vw-knopfreihe"><button class="button" type="submit">Kein Beleg nötig</button></div>
        </form>{self.bh_anfordern_html(bu)}"""
        if self.query_text(query, "embed"):
            return self.send_html(html_text.encode("utf-8"))
        body = f'{self.bh_kopf("bank")}<section class="vw-karte vw-schmal">{html_text}</section>{self.bh_upload_dialog(bu["id"])}<script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>'
        self.admin_seite("Buchung", body)

    def bh_zurueck_bank(self, monat=""):
        """Zurück genau auf die Bank-Ansicht, von der man kam (gleicher Filter, gleiche Suche) – ohne alte Meldungen."""
        from urllib.parse import urlparse, parse_qsl, urlencode
        ref = urlparse(self.headers.get("Referer") or "")
        if ref.path == "/admin/buchhaltung/bank":
            teile = [(k, v) for k, v in parse_qsl(ref.query) if k not in ("msg", "error")]
            return "/admin/buchhaltung/bank?" + urlencode(teile) + ("&" if teile else "")
        return "/admin/buchhaltung/bank?" + (f"monat={quote_plus(monat)}&" if re.match(r"^\d{4}-\d{2}$", monat or "") else "")

    def handle_bh_buchung(self, aktion):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        monat = self.form_value(form, "monat").strip()
        zurueck = self.bh_zurueck_bank(monat) + "v=1"
        if aktion == "regel-neu":
            muster = self.form_value(form, "muster").strip()
            if muster:
                con = bh.db()
                con.execute("INSERT INTO regeln (name, muster, erstellt) VALUES (?, ?, ?)", (muster, muster, bh.jetzt_text()))
                con.commit()
                con.close()
                bh.abgleichen()
            return self.redirect(zurueck + "&msg=" + quote_plus("Regel angelegt."))
        if aktion == "regel-loeschen":
            rid = self.form_value(form, "regel_id")
            if rid.isdigit():
                bh.regel_loeschen(int(rid))
            return self.redirect(zurueck + "&msg=" + quote_plus("Regel gelöscht."))
        bid = self.form_value(form, "buchung_id").strip()
        if not bid.isdigit():
            return self.redirect(zurueck)
        if aktion == "zuordnen":
            belege = [int(k[6:]) for k, v in form.items() if k.startswith("beleg_") and k[6:].isdigit() and v]
            if not belege:
                return self.redirect(zurueck + "&error=" + quote_plus("Bitte mindestens einen Beleg ankreuzen."))
            bh.zuordnen(int(bid), belege)
            return self.redirect(zurueck + "&msg=" + quote_plus("Zugeordnet."))
        if aktion == "loesen":
            beleg = self.form_value(form, "beleg_id")
            bh.zuordnung_loesen(int(bid), int(beleg) if beleg.isdigit() else None)
            return self.redirect(zurueck + "&msg=" + quote_plus("Zuordnung gelöst."))
        if aktion == "kein-beleg":
            muster = self.form_value(form, "muster").strip() if self.form_value(form, "immer") else ""
            bh.kein_beleg(int(bid), muster)
            return self.redirect(zurueck + "&msg=" + quote_plus("Als „kein Beleg nötig“ markiert." + (f" Regel „{muster}“ angelegt." if muster else "")))
        self.redirect(zurueck)

    def handle_bh_konto_upload(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        datei = form.get("datei")
        if not isinstance(datei, UploadedFile) or not datei.content:
            return self.redirect("/admin/buchhaltung/bank?error=" + quote_plus("Bitte eine Datei auswählen."))
        konto = (self.form_value(form, "konto_neu").strip() or self.form_value(form, "konto").strip())[:60]
        try:
            ergebnis = bh.kontoauszug_importieren(datei.content, datei.filename or "auszug", konto)
        except Exception as exc:
            return self.redirect("/admin/buchhaltung/bank?error=" + quote_plus(f"Die Datei konnte nicht gelesen werden: {exc}"))
        z = bh.db()
        letzter = z.execute("SELECT MAX(datum) FROM buchungen WHERE import_id=(SELECT MAX(id) FROM importe)").fetchone()[0]
        z.close()
        monat = (letzter or "")[:7] or bh.jetzt().strftime("%Y-%m")
        self.redirect(f"/admin/buchhaltung/bank?monat={monat}&msg=" + quote_plus(f"{ergebnis['neu']} neue Buchungen übernommen, {ergebnis['doppelt']} waren schon da. Abgleich ist gelaufen."))

    # ---------------------------------------------------------- Monatsexport
    def show_bh_export_zip(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        monat = self.bh_monat(query or {})
        daten, name, _z, _e = bh.monatsexport(monat)
        self.send_bytes(daten, "application/zip", name, inline=False)

    def handle_bh_monat(self, aktion):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        monat = self.form_value(form, "monat").strip()
        if not re.match(r"^\d{4}-\d{2}$", monat):
            return self.redirect("/admin/buchhaltung/export")
        if aktion == "abschliessen":
            bh.monat_abschliessen(monat)
            text = f"Monat {monat[5:]}/{monat[:4]} abgeschlossen."
        else:
            bh.monat_wieder_oeffnen(monat)
            text = f"Monat {monat[5:]}/{monat[:4]} ist wieder offen."
        self.redirect(f"/admin/buchhaltung/export?monat={monat}&msg=" + quote_plus(text))

    # ---------------------------------------------------------- Filiale: Beleg fotografieren
    def show_beleg_foto(self, query=None):
        buyer = self.current_buyer_key()
        if not buyer:
            return self.redirect("/login")
        query = query or {}
        location = find_location(buyer)
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        <section class="vw-karte vw-schmal bh-foto">
            <h2>Beleg fotografieren</h2>
            <p>Kassenbon oder Rechnung, die du bar oder privat bezahlt hast? Foto machen, kurz Betrag eintragen, fertig.</p>
            <form method="post" action="/beleg" enctype="multipart/form-data" class="vw-formular">
                <label class="bh-foto-knopf">📷 Foto aufnehmen oder Datei wählen<input type="file" name="foto" accept="image/*,.pdf" capture="environment" required></label>
                <div class="vw-zwei"><label>Betrag (€)<input name="betrag" inputmode="decimal" placeholder="z. B. 23,90"></label>
                <label>Wofür?<input name="notiz" placeholder="z. B. Milch beim Edeka"></label></div>
                <label>Dein Name<input name="name" placeholder="optional"></label>
                <label class="vw-schalter bh-schalter"><input type="checkbox" name="bar" value="1" checked><span>Bar bezahlt</span></label>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Beleg abschicken</button></div>
            </form>
        </section>"""
        self.send_html(page("Beleg fotografieren", body, buyer_key=buyer))

    def handle_beleg_foto(self):
        buyer = self.current_buyer_key()
        if not buyer:
            return self.redirect("/login")
        form = self.read_form()
        location = find_location(buyer)
        ort = location["name"] if location else buyer
        betrag = self.form_value(form, "betrag").strip()
        notiz = " · ".join(x for x in (self.form_value(form, "notiz").strip(), self.form_value(form, "name").strip()) if x)
        wofuer = self.form_value(form, "notiz").strip()
        vorgaben = {"bar": bool(self.form_value(form, "bar")), "notiz": f"Von {ort}: {notiz}"[:300], "lieferant": (wofuer or f"Barbeleg {ort}")[:60]}
        if betrag and bh.cent(betrag) is not None:
            vorgaben["betrag"] = abs(bh.cent(betrag))
        ids = self.bh_upload_verarbeiten(form, quelle=f"Foto {ort}", vorgaben=vorgaben)
        if not ids:
            return self.redirect("/beleg?error=" + quote_plus("Das Foto konnte nicht gespeichert werden. Bitte noch einmal versuchen."))
        self.redirect("/beleg?msg=" + quote_plus("Danke! Der Beleg ist angekommen."))

    # =================================================================
    #   BUCHHALTUNG: Anfordern · Einkauf prüfen
    # =================================================================
    def bh_adresse_raten(self, buchung):
        """Mail-Adresse des Lieferanten aus früheren Rechnungs-Mails ableiten."""
        con = bh.db()
        try:
            woerter = bh._woerter(buchung["gegenpartei"] + " " + buchung["zweck"])
            for b in con.execute("SELECT lieferant, mail_von FROM belege WHERE mail_von != '' ORDER BY id DESC").fetchall():
                if woerter & bh._woerter(b["lieferant"] + " " + b["mail_von"]):
                    adresse = parseaddr(b["mail_von"])[1]
                    if adresse and not re.search(r"no-?reply|donotreply|nicht-antworten", adresse, re.I):
                        return adresse
            for r in con.execute("SELECT * FROM lieferanten WHERE muster LIKE '%@%'").fetchall():
                if woerter & bh._woerter(r["name"]):
                    return r["muster"]
        finally:
            con.close()
        return ""

    def bh_anfordern_text(self, buchung):
        con = bh.db()
        belege_adresse = bh.einstellung(con, "belege_adresse") or ""
        firma = (bh.einstellung(con, "eigene_namen") or "Opa Peters").split(",")[0].strip()
        con.close()
        betreff = f"Rechnung fehlt: Zahlung über {bh.betrag_text(abs(buchung['betrag']))} vom {bh.datum_de(buchung['datum'])}"
        hinweis = (f"Bitte senden Sie uns die Rechnung an {belege_adresse} – gern auch künftig alle Rechnungen direkt an diese Adresse."
                   if belege_adresse else "Bitte senden Sie uns die Rechnung als PDF per E-Mail.")
        text = (f"Guten Tag,\n\nfür die folgende Zahlung liegt uns leider noch keine Rechnung vor:\n\n"
                f"Datum: {bh.datum_de(buchung['datum'])}\nBetrag: {bh.betrag_text(abs(buchung['betrag']))}\n"
                f"Verwendungszweck: {buchung['zweck'] or '–'}\n\n{hinweis}\n\nVielen Dank und freundliche Grüße\n{firma}")
        return betreff, text

    def bh_anfordern_html(self, bu):
        if bu["betrag"] >= 0 or bu["status"] not in ("offen", "vorschlag"):
            return ""
        con = bh.db()
        bisher = con.execute("SELECT * FROM anforderungen WHERE buchung_id=? ORDER BY id DESC", (bu["id"],)).fetchall()
        con.close()
        an = self.bh_adresse_raten(bu)
        betreff, text = self.bh_anfordern_text(bu)
        mailto = f"mailto:{quote(an)}?subject={quote(betreff)}&body={quote(text)}"
        verlauf = "".join(f'<li>{esc(a["zeit"][:16])} an {esc(a["an"])} ({esc(a["weg"])})</li>' for a in bisher)
        return f"""
        <h4 class="vw-zwischentitel">Rechnung beim Lieferanten anfordern</h4>
        {f'<ul class="bh-importe">{verlauf}</ul>' if verlauf else ''}
        <form method="post" action="/admin/buchhaltung/buchung/anfordern" class="vw-formular">
            <input type="hidden" name="buchung_id" value="{bu['id']}"><input type="hidden" name="monat" value="{esc((bu['datum'] or '')[:7])}">
            <label>An<input type="email" name="an" value="{esc(an)}" placeholder="rechnung@lieferant.de" required></label>
            <label>Betreff<input name="betreff" value="{esc(betreff)}"></label>
            <label>Text<textarea name="text" rows="9">{esc(text)}</textarea></label>
            <div class="vw-knopfreihe">
                <button class="primary" type="submit" {'disabled title="E-Mail-Versand ist auf dem Server nicht eingerichtet"' if not versand_bereit("beleg_anfordern") else ''}>Anfordern</button>
                <a class="button" href="{esc(mailto)}" data-bh-mailto>Im eigenen Mail-Programm öffnen</a>
            </div>
        </form>"""

    def handle_bh_anfordern(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        bid = self.form_value(form, "buchung_id").strip()
        monat = self.form_value(form, "monat").strip()
        zurueck = self.bh_zurueck_bank(monat) + "v=1"
        an = self.form_value(form, "an").strip()
        if not bid.isdigit() or not email_sieht_gueltig_aus(an):
            return self.redirect(zurueck + "&error=" + quote_plus("Bitte eine gültige E-Mail-Adresse eintragen."))
        ok, fehler = mail_senden(an, self.form_value(form, "betreff").strip()[:200], self.form_value(form, "text")[:5000], "beleg_anfordern")
        if not ok:
            return self.redirect(zurueck + "&error=" + quote_plus(f"Mail ging nicht raus: {fehler}"))
        con = bh.db()
        con.execute("INSERT INTO anforderungen (buchung_id, an, zeit, weg) VALUES (?, ?, ?, 'Mail')", (int(bid), an, bh.jetzt_text()))
        bh.protokolliere(con, "anforderung", f"Buchung {bid}: Rechnung angefordert bei {an}")
        con.commit()
        con.close()
        self.redirect(zurueck + "&msg=" + quote_plus(f"Rechnung bei {an} angefordert."))

    # ---------------------------------------------------------- Einkauf prüfen
    def bh_einkauf_pruefen(self, beleg):
        """Vergleicht eine Eingangsrechnung mit den Bestellungen beim selben Lieferanten."""
        if beleg["art"] != "ER" or not beleg["lieferant"] or not beleg["datum"]:
            return None
        con = db()
        quellen = [r[0] for r in con.execute("SELECT DISTINCT source FROM order_items WHERE deleted_at IS NULL AND source != '' AND unternehmen_id=?", (unternehmen_jetzt(),))]
        con.close()
        passend = [q for q in quellen if bh.gleicher_lieferant(q, beleg["lieferant"])]
        if not passend:
            return None
        try:
            rechnungstag = datetime.strptime(beleg["datum"], "%Y-%m-%d")
        except ValueError:
            return None
        von, bis = rechnungstag - timedelta(days=21), rechnungstag + timedelta(days=3)
        con = db()
        alle = con.execute("SELECT id, location, created_at FROM orders WHERE unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
        con.close()
        orders = [o for o in alle if von <= parse_order_created_at(o["created_at"]) <= bis]
        bestellt = {}
        for item in bestell_positionen([o["id"] for o in orders], nur_offene=False):
            if item["source"] not in passend:
                continue
            key = (item["product_name"] or "", item["package_size"] or "")
            e = bestellt.setdefault(key, {"name": key[0], "gebinde": key[1], "menge": 0, "orte": {}})
            e["menge"] += int(item["quantity"] or 0)
            ort = next((o["location"] for o in orders if o["id"] == item["order_id"]), "")
            e["orte"][ort] = e["orte"].get(ort, 0) + int(item["quantity"] or 0)
        posten, herkunft = bh.positionen(beleg["id"])
        preise = {(bh.schluessel_text(a["artikel"])): a for a in bh.preisentwicklung(beleg["lieferant"]) if a["beleg_id"] == beleg["id"]}
        # bestes Paar je Bestellposition suchen (gierig nach Ähnlichkeit)
        paare = sorted(((bh.namens_aehnlichkeit(b["name"] + " " + b["gebinde"], p["name"]), bi, pi)
                        for bi, b in enumerate(bestellt.values()) for pi, p in enumerate(posten)), reverse=True)
        b_frei, p_frei, zuordnung = set(range(len(bestellt))), set(range(len(posten))), {}
        for wert, bi, pi in paare:
            if wert < 0.5:
                break
            if bi in b_frei and pi in p_frei:
                zuordnung[bi] = pi
                b_frei.discard(bi)
                p_frei.discard(pi)
        zeilen = []
        liste_b = list(bestellt.values())
        for bi, b in enumerate(liste_b):
            p = posten[zuordnung[bi]] if bi in zuordnung else None
            if p is None:
                status = "fehlt" if posten else "unbekannt"
            elif abs((p["menge"] or 0) - b["menge"]) < 0.01:
                status = "ok"
            else:
                status = "menge"
            preis = preise.get(bh.schluessel_text(p["name"])) if p else None
            zeilen.append({"bestellt": b, "position": p, "status": status, "preis": preis})
        extra = [posten[pi] for pi in sorted(p_frei)]
        abweichungen = sum(1 for z in zeilen if z["status"] in ("fehlt", "menge")) + len(extra)
        erhoehungen = [a for a in preise.values() if a["prozent"] > 0]
        return {"quelle": passend[0], "orders": orders, "zeilen": zeilen, "extra": extra, "herkunft": herkunft,
                "posten": posten, "abweichungen": abweichungen, "erhoehungen": erhoehungen, "bestellt": bool(bestellt)}

    def bh_pruef_marke(self, ergebnis):
        if ergebnis is None:
            return ""
        if not ergebnis["posten"]:
            return '<span class="vw-marke grau">Positionen nicht lesbar</span>'
        if not ergebnis["bestellt"]:
            return '<span class="vw-marke grau">keine Bestellung gefunden</span>'
        teile = []
        if ergebnis["abweichungen"]:
            teile.append(f'<span class="vw-marke rot">⚠ {ergebnis["abweichungen"]} Abweichung(en)</span>')
        else:
            teile.append('<span class="vw-marke gruen">✓ passt zur Bestellung</span>')
        if ergebnis["erhoehungen"]:
            teile.append(f'<span class="vw-marke honig">↑ {len(ergebnis["erhoehungen"])} Preis(e) gestiegen</span>')
        return " ".join(teile)

    def bh_pruef_tabelle(self, beleg, ergebnis):
        if ergebnis is None:
            return ""
        if not ergebnis["bestellt"]:
            return f'<p class="vw-klein">Im Bestellsystem gibt es rund um den {esc(bh.datum_de(beleg["datum"]))} keine Bestellungen bei {esc(ergebnis["quelle"])}.</p>'
        zeilen = []
        for z in ergebnis["zeilen"]:
            b, p = z["bestellt"], z["position"]
            marke = {"ok": '<span class="vw-marke gruen">✓</span>', "menge": '<span class="vw-marke rot">Menge anders</span>',
                     "fehlt": '<span class="vw-marke rot">nicht berechnet</span>', "unbekannt": '<span class="vw-marke grau">?</span>'}[z["status"]]
            preis = ""
            if z["preis"]:
                a = z["preis"]
                preis = f'<small class="vw-klein-block {"minus" if a["prozent"] > 0 else "plus"}">{"↑" if a["prozent"] > 0 else "↓"} {str(a["prozent"]).replace(".", ",")} % (vorher {esc(bh.betrag_text(a["alt"]))})</small>'
            orte = ", ".join(f"{o} {m}" for o, m in b["orte"].items())
            zeilen.append(
                f'<tr><td><b>{esc(b["name"])}</b><small class="vw-klein-block">{esc(b["gebinde"])} · {esc(orte)}</small></td>'
                f'<td class="zahl">{b["menge"]}</td>'
                f'<td>{esc(p["name"]) if p else "–"}</td>'
                f'<td class="zahl">{(("%g" % p["menge"]) + " " + esc(p["einheit"] or "")) if p else "–"}</td>'
                f'<td class="zahl">{esc(bh.betrag_text(p["einzelpreis"])) if p and p["einzelpreis"] is not None else "–"}{preis}</td>'
                f'<td>{marke}</td></tr>'
            )
        for p in ergebnis["extra"]:
            zeilen.append(
                f'<tr class="bh-extra"><td>–</td><td class="zahl">–</td><td><b>{esc(p["name"])}</b></td>'
                f'<td class="zahl">{"%g" % (p["menge"] or 0)} {esc(p["einheit"] or "")}</td><td class="zahl">{esc(bh.betrag_text(p["einzelpreis"]))}</td>'
                f'<td><span class="vw-marke rot">nicht bestellt</span></td></tr>'
            )
        hinweis = ""
        if ergebnis["posten"] and ergebnis["herkunft"] == "PDF-Text":
            hinweis = '<p class="vw-klein">Positionen aus dem PDF-Text gelesen – bei ungewöhnlichem Rechnungslayout kann eine Zeile fehlen. E-Rechnungen (ZUGFeRD/XRechnung) werden genau gelesen.</p>'
        elif not ergebnis["posten"]:
            hinweis = '<p class="vw-klein">Die Positionen dieser Rechnung konnten nicht gelesen werden (z. B. Scan oder ungewöhnliches Layout). Die Bestellung steht trotzdem zum Vergleich da.</p>'
        return f"""
        <p class="vw-klein">Verglichen mit Bestellungen bei <b>{esc(ergebnis['quelle'])}</b> vom {esc(bh.datum_de((datetime.strptime(beleg['datum'], '%Y-%m-%d') - timedelta(days=21)).date().isoformat()))} bis zum Rechnungsdatum.</p>
        <div class="vw-tabelle-wrap"><table class="vw-tabelle bh-pruef">
            <tr><th>Bestellt</th><th class="zahl">Menge</th><th>Auf der Rechnung</th><th class="zahl">Menge</th><th class="zahl">Einzelpreis</th><th></th></tr>
            {''.join(zeilen)}
        </table></div>{hinweis}"""

    def show_bh_einkauf(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        tage = 120
        grenze = (bh.jetzt() - timedelta(days=tage)).date().isoformat()
        con = bh.db()
        belege = con.execute("SELECT * FROM belege WHERE art='ER' AND status NOT IN ('ignoriert','doppelt','portal') AND datum >= ? ORDER BY datum DESC", (grenze,)).fetchall()
        con.close()
        karten = []
        for b in belege:
            ergebnis = self.bh_einkauf_pruefen(b)
            if ergebnis is None:
                continue
            karten.append(f"""
            <details class="vw-karte bh-pruef-karte" id="e-{b['id']}" {'open' if ergebnis['abweichungen'] or ergebnis['erhoehungen'] else ''}>
                <summary><span><b>{esc(b['lieferant'])}</b> · {esc(bh.datum_de(b['datum']))} · {esc(b['rechnungsnr'] or 'ohne Nr.')} · {esc(bh.betrag_text(b['betrag']))}</span><span>{self.bh_pruef_marke(ergebnis)}</span></summary>
                {self.bh_pruef_tabelle(b, ergebnis)}
                <p class="vw-klein"><a href="/admin/buchhaltung/datei?id={b['id']}" target="_blank" rel="noopener">Rechnung ansehen</a></p>
            </details>""")
        erhoehungen = [a for a in bh.preisentwicklung() if a["prozent"] > 0][:30]
        preis_zeilen = "".join(
            f'<tr><td>{esc(bh.datum_de(a["datum_neu"]))}</td><td>{esc(a["lieferant"])}</td><td><b>{esc(a["artikel"])}</b></td>'
            f'<td class="zahl">{esc(bh.betrag_text(a["alt"]))}</td><td class="zahl"><b>{esc(bh.betrag_text(a["neu"]))}</b></td><td class="zahl minus">+{str(a["prozent"]).replace(".", ",")} %</td></tr>'
            for a in erhoehungen
        )
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.bh_kopf('einkauf', 'Stimmt die Rechnung mit dem überein, was bestellt wurde? Und sind Preise gestiegen?')}
        <section class="vw-karte">
            <div class="vw-karte-kopf"><h3>Preiserhöhungen</h3><span class="vw-zahl {'rot' if erhoehungen else ''}">{len(erhoehungen)}</span></div>
            {f'<div class="vw-tabelle-wrap vw-ohne-rand"><table class="vw-tabelle"><tr><th>Seit</th><th>Lieferant</th><th>Artikel</th><th class="zahl">vorher</th><th class="zahl">jetzt</th><th class="zahl">Plus</th></tr>{preis_zeilen}</table></div>' if erhoehungen else '<p class="vw-leer">Keine Preiserhöhungen gefunden. Preise werden erkannt, sobald von einem Lieferanten mindestens zwei Rechnungen mit lesbaren Positionen da sind.</p>'}
        </section>
        <h3 class="vw-tag">Rechnungen der letzten {tage} Tage von Lieferanten aus dem Bestellsystem</h3>
        {''.join(karten) or '<p class="vw-leer">Noch keine Rechnungen von Lieferanten, bei denen über das Bestellsystem bestellt wird. Der Abgleich klappt, wenn der Lieferantenname auf der Rechnung zur „Bezugsquelle“ im Sortiment passt.</p>'}
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Einkauf prüfen", body)


    # =================================================================
    #   KALKULATION: Preise · Rezepte · Zielmarge
    # =================================================================
    def kalk_kopf(self, titel, unter="", aktionen="", aktiv="uebersicht"):
        reiter = [
            ("uebersicht", "Sorten", "/admin/kalkulation"),
            ("rezepte", "Rezepte", "/admin/rezepte"),
            ("preise", "Einkaufspreise", "/admin/kalkulation/preise"),
            ("auswirkungen", "Preisauswirkungen", "/admin/kalkulation/auswirkungen"),
            ("rechnungen", "Rechnungen", "/admin/rechnungen"),
        ]
        return admin_kopf(titel, unter, aktionen, reiter, aktiv)

    def show_kalkulation(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        standard = kalk_standardfaktor()
        daten = alle_rezepte_rechnen()
        unter_ziel = [(r, k) for r, k in daten if k["status"] == "unter_ziel"]
        unvollstaendig = [(r, k) for r, k in daten if k["status"] == "unvollstaendig"]

        zeilen = []
        for rezept, k in daten:
            if k["status"] == "unter_ziel":
                marke = '<span class="vw-marke fehlt">unter Ziel</span>'
            elif k["status"] == "ok":
                marke = '<span class="vw-marke da">ok</span>'
            elif k["status"] == "unvollstaendig":
                marke = '<span class="vw-marke frage">Daten fehlen</span>'
            else:
                marke = '<span class="vw-marke grau">offen</span>'
            hinweis = ""
            if k["status"] == "unter_ziel" and k["luecke_brutto"]:
                teuerste = k["teuerste"]
                treiber = f' · größter Posten: {esc(teuerste["name"])}' if teuerste else ""
                hinweis = (f'<small class="vw-klein-block">{geld(k["luecke_brutto"])} zu günstig – '
                           f'mindestens {geld(k["mindest_brutto"])} brutto{treiber}</small>')
            elif k["status"] == "unvollstaendig":
                hinweis = f'<small class="vw-klein-block">{esc(k["probleme"][0])}{" …" if len(k["probleme"]) > 1 else ""}</small>'
            zeilen.append(f"""
            <tr data-suche="{esc(rezept['name'] or '')} {esc(rezept['einheit'] or '')}">
                <td><a href="/admin/kalkulation/rezept?id={rezept['id']}"><b>{esc(rezept['name'])}</b></a>
                    <small class="vw-klein-block">{zahl_kurz(k['menge'])} {esc(rezept['einheit'])}
                    {f"· {zahl_kurz(rezept['portionen'])} Portionen" if rezept['portionen'] else ""}</small></td>
                <td class="zahl">{geld(k['vk_einheit_brutto']) if k['vk_einheit_brutto'] is not None else '–'}
                    <small class="vw-klein-block">je {esc(BASIS_NAME.get(rezept['einheit'], rezept['einheit']))}</small></td>
                <td class="zahl">{geld(k['je_portion']) if k['je_portion'] is not None else '–'}</td>
                <td class="zahl">{geld(k['vk_brutto']) if k['vk_brutto'] else '–'}</td>
                <td class="zahl">{faktor_text(k['ist_faktor'])}</td>
                <td class="zahl">{faktor_text(k['ziel_faktor'])}</td>
                <td class="zahl">{geld(k['empfohlen_brutto']) if k['empfohlen_brutto'] is not None else '–'}</td>
                <td>{marke}{hinweis}</td>
            </tr>""")

        warnung = ""
        if unter_ziel:
            punkte = "".join(
                f'<li><a href="/admin/kalkulation/rezept?id={r["id"]}">{esc(r["name"])}</a> – '
                f'{faktor_text(k["ist_faktor"])} statt {faktor_text(k["ziel_faktor"])}, '
                f'{geld(k["luecke_brutto"])} fehlen</li>'
                for r, k in unter_ziel if k["luecke_brutto"])
            warnung = f"""
            <section class="vw-karte vw-warnung">
                <h3>{len(unter_ziel)} {"Sorte liegt" if len(unter_ziel) == 1 else "Sorten liegen"} unter der Zielmarge</h3>
                <ul class="vw-liste-punkte">{punkte}</ul>
            </section>"""

        con_k = db()
        offene_n = kalk.kennzahlen_offen(con_k, unternehmen_jetzt())
        con_k.close()
        offene_auswirkungen_hinweis = (f'<section class="vw-karte vw-warnung"><h3>{offene_n} Preisänderung(en) warten auf Ihre Entscheidung</h3>'
                                       f'<p>Einkaufspreise haben sich geändert. <a href="/admin/kalkulation/auswirkungen">Betroffene Rezepte und Preisvorschläge ansehen ›</a></p></section>') if offene_n else ""
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.kalk_kopf('Kalkulation',
                        f'Wareneinsatz mal Faktor ergibt den Mindestpreis. Standardfaktor {faktor_text(standard)} – je Sorte änderbar.',
                        '<a class="button primary" href="/admin/kalkulation/rezept?id=neu">+ Neue Sorte</a>')}
        {offene_auswirkungen_hinweis}
        {warnung}
        <section class="vw-karte">
            {suchfeld("kalkSuche", "Sorte suchen", "#kalkListe tr[data-suche]", einheit="Sorten") if len(daten) > 5 else ""}
            <table class="vw-tabelle">
                <thead><tr><th>Sorte</th><th class="zahl">Mindestpreis je Einheit</th><th class="zahl">Wareneinsatz je Portion</th><th class="zahl">Verkauf brutto</th>
                <th class="zahl">Faktor</th><th class="zahl">Ziel</th><th class="zahl">Empfohlen (brutto)</th><th>Status</th></tr></thead>
                <tbody id="kalkListe">{''.join(zeilen) or '<tr><td colspan="8"><p class="vw-leer">Noch keine Sorte angelegt. Oben rechts auf „Neue Sorte“.</p></td></tr>'}</tbody>
            </table>
            {f'<p class="vw-klein">{len(unvollstaendig)} Sorte(n) lassen sich noch nicht rechnen, weil Einkaufspreise oder Gebindeangaben fehlen – siehe <a href="/admin/kalkulation/preise">Einkaufspreise</a>.</p>' if unvollstaendig else ''}
        </section>
        <section class="vw-karte vw-schmal">
            <h3>Zielmarge</h3>
            <form method="post" action="/admin/kalkulation/einstellungen" class="vw-inline-form">
                <label class="vw-wachsen">Standard-Aufschlagsfaktor
                    <input name="faktor" inputmode="decimal" value="{zahl_kurz(standard)}" required></label>
                <button class="primary" type="submit">Speichern</button>
            </form>
            <p class="vw-klein">Faktor 4 heißt: Der Nettoverkaufspreis soll mindestens das Vierfache des Wareneinsatzes betragen.
            Verglichen wird netto – die Mehrwertsteuer rechnet das System je Sorte heraus.</p>
        </section>
        """
        self.admin_seite("Kalkulation", body)

    def show_kalk_rezept(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        kennung = self.query_text(query, "id")
        neu = (kennung == "neu" or not kennung)
        if neu:
            body = f"""
            {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
            {self.kalk_kopf('Neue Sorte', 'Erst anlegen, danach die Zutaten eintragen.')}
            <section class="vw-karte vw-schmal">
                <form method="post" action="/admin/kalkulation/rezept/neu" class="vw-formular">
                    <label>Name der Sorte<input name="name" required placeholder="z. B. Stracciatella"></label>
                    <label>Einheit der Sorte{einheit_auswahl('einheit', 'l')}</label>
                    <label>Portionen je Charge<input name="portionen" inputmode="decimal" placeholder="z. B. 45 Kugeln"></label>
                    <p class="vw-klein">Die hergestellte Menge rechnet das System aus den Zutaten –
                    du kannst sie später auch von Hand setzen.</p>
                    <button class="primary" type="submit">Anlegen</button>
                </form>
            </section>"""
            return self.admin_seite("Neue Sorte", body)

        rezept, zutaten = rezept_laden(int(kennung) if kennung.isdigit() else -1)
        if not rezept:
            return self.redirect("/admin/kalkulation?error=" + quote_plus("Diese Sorte gibt es nicht mehr."))
        k = rezept_rechnen(rezept, zutaten)

        zutat_zeilen = []
        for p in k["posten"]:
            hinweis = f'<small class="vw-klein-block vw-rot">{esc(p["hinweis"])}</small>' if p["hinweis"] else ""
            if p.get("ist_unterrezept"):
                namens_zelle = f'<a href="/admin/kalkulation/rezept?id={p["unterrezept_id"]}"><b>{esc(p["name"])}</b></a><small class="vw-klein-block">Unterrezept</small>'
                preis_zelle = "–"
            else:
                namens_zelle = f'<b>{esc(p["name"])}</b><small class="vw-klein-block">{esc(p["gebinde"])}</small>'
                try:
                    je_einheit = (p["kosten"] / float(p["menge"])) if (p["kosten"] is not None and float(p["menge"] or 0) > 0) else None
                except (TypeError, ValueError):
                    je_einheit = None
                stand_text = (f'<small class="vw-klein-block">Preisstand {datetime.strptime(p["preis_stand"][:10], "%Y-%m-%d").strftime("%d.%m.%Y")}</small>'
                              if p.get("preis_stand") and len(p["preis_stand"]) >= 10 else "")
                preis_zelle = (f'{geld(je_einheit)} netto je {esc(p["einheit"])}{stand_text}' if je_einheit is not None else '<span class="vw-rot">fehlt</span>')
            zutat_zeilen.append(f"""
            <tr>
                <td>{namens_zelle}{hinweis}</td>
                <td>
                    <form method="post" action="/admin/kalkulation/zutat/speichern" class="vw-inline-form">
                        <input type="hidden" name="zutat_id" value="{p['id']}">
                        <input type="hidden" name="rezept_id" value="{rezept['id']}">
                        <input name="menge" inputmode="decimal" value="{zahl_kurz(p['menge'])}" aria-label="Menge" required>
                        {einheit_auswahl('einheit', p['einheit'])}
                        <button class="button" type="submit">Ändern</button>
                    </form>
                </td>
                <td class="zahl">{preis_zelle}</td>
                <td class="zahl">{geld(p['kosten']) if p['kosten'] is not None else '<span class="vw-rot">–</span>'}</td>
                <td>
                    <form method="post" action="/admin/kalkulation/zutat/loeschen" data-vw-confirm="Zutat entfernen?">
                        <input type="hidden" name="zutat_id" value="{p['id']}">
                        <input type="hidden" name="rezept_id" value="{rezept['id']}">
                        <button class="danger" type="submit">Entfernen</button>
                    </form>
                </td>
            </tr>""")

        con = db()
        produkte = con.execute(
            "SELECT id, name, package_size, einkaufspreis, artikelnummer, category, source FROM products WHERE active=1 AND deleted_at IS NULL AND unternehmen_id=? ORDER BY name COLLATE NOCASE",
            (unternehmen_jetzt(),)
        ).fetchall()
        artikel_bezug = such.bezugsinfo(con, unternehmen_jetzt())
        unter_rezepte = con.execute("SELECT id, name FROM rezepte WHERE unternehmen_id=? AND id<>? ORDER BY name COLLATE NOCASE", (unternehmen_jetzt(), rezept["id"])).fetchall()
        shop_liste = con.execute("SELECT id, name FROM shop_produkte WHERE unternehmen_id=? ORDER BY name COLLATE NOCASE", (unternehmen_jetzt(),)).fetchall() if dbk.hat_tabelle(con, "shop_produkte") else []
        vk_verlauf = kalk.vk_historie(con, unternehmen_jetzt(), rezept["id"], 10)
        kennung_vorschlag = kalk.vorschlag_kennung(con, unternehmen_jetzt(), rezept["id"])
        con.close()
        auswahl = "".join(such.artikel_option(p, artikel_bezug, mit_preis=True, geld=geld, ohne_preis_hinweis=True) for p in produkte)
        unter_auswahl = "".join(f'<option value="{u["id"]}">{esc(u["name"])}</option>' for u in unter_rezepte)

        if k["status"] == "unter_ziel":
            ampel = (f'<div class="vw-hinweis vw-rot"><b>Unter Zielmarge.</b> Mindestens {geld(k["mindest_brutto"])} brutto '
                     f'je Portion nötig, aktuell {geld(k["vk_brutto"])} – es fehlen {geld(k["luecke_brutto"])}.</div>')
        elif k["status"] == "ok":
            ampel = f'<div class="vw-hinweis"><b>Marge erreicht.</b> Faktor {faktor_text(k["ist_faktor"])} bei Ziel {faktor_text(k["ziel_faktor"])}.</div>'
        elif k["status"] == "unvollstaendig":
            ampel = ('<div class="vw-hinweis vw-rot"><b>Noch nicht rechenbar:</b><br>'
                     + "<br>".join(esc(p) for p in k["probleme"]) + "</div>")
        else:
            ampel = '<div class="vw-hinweis">Trag Portionen und Verkaufspreis ein, dann rechnet das System die Marge aus.</div>'

        if k["menge_auto"] and k["menge_aus_zutaten"] > 0:
            offen = (f' · nicht mitgezählt: {esc(", ".join(k["menge_offen"]))}' if k["menge_offen"] else "")
            menge_herkunft = f'<small class="vw-klein-block">aus den Zutaten gerechnet{offen}</small>'
        elif k["menge_auto"]:
            menge_herkunft = '<small class="vw-klein-block">noch keine Zutat mit kg oder Liter – solange gilt der Wert von Hand</small>'
        else:
            menge_herkunft = (f'<small class="vw-klein-block">von Hand gesetzt · aus den Zutaten wären es '
                              f'{zahl_kurz(k["menge_aus_zutaten"])} {esc(rezept["einheit"])}</small>'
                              if k["menge_aus_zutaten"] > 0 else '<small class="vw-klein-block">von Hand gesetzt</small>')

        if k["vk_einheit_brutto"] is not None:
            ist_zeile = (f'<tr><td>dein Portionspreis ergibt</td><td class="zahl">{geld(k["ist_einheit_brutto"])}</td></tr>'
                         if k["ist_einheit_brutto"] is not None else "")
            preis_je_einheit = f"""
            <section class="vw-karte vw-schmal">
                <h3>Verkaufspreis je {esc(BASIS_NAME.get(rezept['einheit'], rezept['einheit']))}</h3>
                <table class="vw-tabelle">
                    <tr><td>Wareneinsatz</td><td class="zahl">{geld(k['einsatz_je_einheit'])}</td></tr>
                    <tr><td>× Zielfaktor {faktor_text(k['ziel_faktor'])} = netto</td><td class="zahl">{geld(k['vk_einheit_netto'])}</td></tr>
                    <tr><td><b>brutto mit {zahl_kurz(k['mwst'])} % MwSt</b></td><td class="zahl"><b>{geld(k['vk_einheit_brutto'])}</b></td></tr>
                    {ist_zeile}
                </table>
                <p class="vw-klein">So viel muss die Sorte je {esc(BASIS_NAME.get(rezept['einheit'], rezept['einheit']))}
                bringen, damit der Zielfaktor steht – unabhängig davon, wie du sie portionierst.</p>
            </section>"""
        else:
            preis_je_einheit = ""

        stand_text = ""
        if k.get("preis_stand") and len(k["preis_stand"]) >= 10:
            stand_text = f' · letzte Preisaktualisierung einer Zutat: {datetime.strptime(k["preis_stand"][:10], "%Y-%m-%d").strftime("%d.%m.%Y")}'
        abw = k.get("abweichung_brutto")
        shop_gewaehlt = rezept["shop_produkt_id"] if "shop_produkt_id" in rezept.keys() else None
        shop_optionen = '<option value="">– keine Verknüpfung –</option>' + "".join(
            f'<option value="{x["id"]}"{" selected" if x["id"] == shop_gewaehlt else ""}>{esc(x["name"])}</option>' for x in shop_liste)
        uebernehmen_form = ""
        if k["empfohlen_brutto"] is not None:
            uebernehmen_form = f"""
            <form method="post" action="/admin/kalkulation/rezept/preis" class="vw-inline-form" data-vw-confirm="Verkaufspreis auf {geld(k['empfohlen_brutto'])} (brutto) ändern?">
                <input type="hidden" name="rezept_id" value="{rezept['id']}"><input type="hidden" name="neu_preis" value="{zahl_kurz(k['empfohlen_brutto'])}"><input type="hidden" name="kennung" value="{kennung_vorschlag}">
                {'<label class="vw-klein"><input type="checkbox" name="shop_mit" value="1"> auch im verknüpften Shop-Produkt ändern (nie automatisch auf der Website)</label>' if shop_gewaehlt else ''}
                <button class="primary" type="submit">Empfohlenen Preis übernehmen</button>
            </form>"""
        hist_zeilen = "".join(f'<tr><td>{esc(h["zeit"][:10])}</td><td class="zahl">{geld(h["alt_brutto"]) if h["alt_brutto"] else "–"} → <b>{geld(h["neu_brutto"])}</b></td><td>{esc(h["benutzer"])}</td><td>{esc(h["grund"] or "")}</td></tr>' for h in vk_verlauf)
        empfehlung_html = f"""
        <section class="vw-karte">
            <h3>Verkaufspreis-Empfehlung</h3>
            <table class="vw-tabelle">
                <tr><td>Warenkosten je Portion (netto)</td><td class="zahl">{geld(k['je_portion']) if k['je_portion'] is not None else '–'}</td></tr>
                <tr><td>Verkaufspreis aktuell (brutto / netto)</td><td class="zahl">{geld(k['vk_brutto']) if k['vk_brutto'] else '–'} / {geld(k['vk_netto']) if k['vk_netto'] else '–'}</td></tr>
                <tr><td>Faktor tatsächlich / gewünscht</td><td class="zahl">{faktor_text(k['ist_faktor']) if k['ist_faktor'] else '–'} / {faktor_text(k['ziel_faktor'])}</td></tr>
                <tr><td><b>Empfohlener Verkaufspreis (brutto)</b></td><td class="zahl"><b>{geld(k['empfohlen_brutto']) if k['empfohlen_brutto'] is not None else '– (Kalkulation unvollständig)'}</b></td></tr>
                <tr><td>Abweichung zum aktuellen Preis</td><td class="zahl">{(('+' if abw > 0 else '') + geld(abw)) if abw is not None else '–'}</td></tr>
            </table>
            <p class="vw-klein">{esc(k['netto_hinweis'])}{stand_text}. Der Verkaufspreis ändert sich nie von selbst.</p>
            {uebernehmen_form}
            <form method="post" action="/admin/kalkulation/rezept/shop" class="vw-inline-form">
                <input type="hidden" name="rezept_id" value="{rezept['id']}">
                <label>Verknüpftes Shop-Produkt<select name="shop_produkt_id">{shop_optionen}</select></label>
                <button class="button" type="submit">Verknüpfung speichern</button>
            </form>
            {f'<details class="vw-aufklapp"><summary>Änderungen des Verkaufspreises</summary><div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Datum</th><th class="zahl">Preis</th><th>Von</th><th>Grund</th></tr>{hist_zeilen}</table></div></details>' if hist_zeilen else ''}
        </section>"""
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.kalk_kopf(rezept['name'], 'Zutaten, Preise und Marge dieser Sorte.',
                        '<a class="button" href="/admin/rezepte/blatt?id=' + str(rezept['id']) + '">Rezeptblatt</a>'
                        '<a class="button" href="/admin/kalkulation">Zurück zur Übersicht</a>')}
        {ampel}
        <section class="vw-karte">
            <h3>Zutaten</h3>
            <table class="vw-tabelle">
                <thead><tr><th>Artikel</th><th>Menge</th><th class="zahl">Einkaufspreis (netto)</th><th class="zahl">Kosten</th><th></th></tr></thead>
                <tbody>{''.join(zutat_zeilen) or '<tr><td colspan="5"><p class="vw-leer">Noch keine Zutat eingetragen.</p></td></tr>'}</tbody>
                <tfoot>
                <tr><td><b>Hergestellte Menge</b>{menge_herkunft}</td><td></td><td></td>
                <td class="zahl"><b>{zahl_kurz(k['menge'])} {esc(rezept['einheit'])}</b></td><td></td></tr>
                <tr><td><b>Wareneinsatz je Charge (netto){' – unvollständig' if not k['vollstaendig'] else ''}</b></td><td></td><td></td>
                <td class="zahl"><b>{geld(k['wareneinsatz'])}</b></td><td></td></tr>
                <tr><td>je {esc(BASIS_NAME.get(rezept['einheit'], rezept['einheit']))}</td><td></td><td></td>
                <td class="zahl">{geld(k['einsatz_je_einheit']) if k['einsatz_je_einheit'] is not None else '–'}</td><td></td></tr>
                </tfoot>
            </table>
            <form method="post" action="/admin/kalkulation/zutat/speichern" class="vw-inline-form">
                <input type="hidden" name="rezept_id" value="{rezept['id']}">
                <label class="vw-wachsen">Zutat hinzufügen (zentraler Artikel)<select name="product_id">
                    <option value="">Artikel wählen …</option>{auswahl}</select></label>
                {f'<label class="vw-wachsen">oder Unterrezept<select name="unterrezept_id"><option value="">–</option>{unter_auswahl}</select></label>' if unter_auswahl else ''}
                <label>Menge<input name="menge" inputmode="decimal" required></label>
                <label>Einheit{einheit_auswahl('einheit', 'kg')}</label>
                <button class="primary" type="submit">Hinzufügen</button>
            </form>
        </section>
        <section class="vw-karte vw-schmal">
            <h3>Preis und Ziel</h3>
            <form method="post" action="/admin/kalkulation/rezept/speichern" class="vw-formular">
                <input type="hidden" name="rezept_id" value="{rezept['id']}">
                <label>Name<input name="name" value="{esc(rezept['name'])}" required></label>
                <label class="vw-haken-zeile"><input type="checkbox" name="menge_auto" value="1" {'checked' if k['menge_auto'] else ''}>
                    <span class="vw-haken-text">Hergestellte Menge aus den Zutaten rechnen</span></label>
                <div class="vw-zwei">
                    <label>Menge von Hand<input name="menge" inputmode="decimal" value="{zahl_kurz(rezept['menge'])}" required></label>
                    <label>Einheit{einheit_auswahl('einheit', rezept['einheit'])}</label>
                </div>
                <div class="vw-zwei">
                    <label>Portionen je Charge<input name="portionen" inputmode="decimal" value="{zahl_kurz(rezept['portionen']) if rezept['portionen'] else ''}"></label>
                    <label>Verkaufspreis je Portion (brutto)<input name="verkaufspreis" inputmode="decimal" value="{zahl_kurz(rezept['verkaufspreis']) if rezept['verkaufspreis'] else ''}"></label>
                </div>
                <div class="vw-zwei">
                    <label>Mehrwertsteuer %<input name="mwst" inputmode="decimal" value="{zahl_kurz(k['mwst'])}"></label>
                    <label>Zielfaktor (leer = Standard {faktor_text(kalk_standardfaktor())})
                        <input name="faktor" inputmode="decimal" value="{zahl_kurz(rezept['faktor']) if rezept['faktor'] else ''}"></label>
                </div>
                <button class="primary" type="submit">Speichern</button>
            </form>
            <p class="vw-klein">Netto-Verkaufspreis: {geld(k['vk_netto']) if k['vk_netto'] else '–'} ·
            Wareneinsatz je Portion: {geld(k['je_portion']) if k['je_portion'] is not None else '–'} ·
            Mindestpreis brutto: {geld(k['mindest_brutto']) if k['mindest_brutto'] is not None else '–'}</p>
            <form method="post" action="/admin/kalkulation/rezept/loeschen" data-vw-confirm="Sorte „{esc(rezept['name'])}“ mit allen Zutaten löschen?">
                <input type="hidden" name="rezept_id" value="{rezept['id']}">
                <button class="danger" type="submit">Sorte löschen</button>
            </form>
        </section>
        {preis_je_einheit}
        {empfehlung_html}
        """
        self.admin_seite(rezept["name"], body)

    # ------------------------------------------------- Rezeptdatenbank
    def show_rezepte(self, query=None):
        """Alle Sorten als Rezeptsammlung: was drin ist, was es kostet, was es bringen muss."""
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        daten = alle_rezepte_rechnen()
        zeilen = []
        for rezept, k in daten:
            zutaten_text = ", ".join(p["name"] for p in k["posten"][:4])
            if len(k["posten"]) > 4:
                zutaten_text += f" … (+{len(k['posten']) - 4})"
            einheit_name = BASIS_NAME.get(rezept["einheit"], rezept["einheit"])
            zeilen.append(f"""
            <tr data-suche="{esc(" ".join([rezept["name"] or "", rezept["einheit"] or ""] + [p["name"] for p in k["posten"]]))}">
                <td><a href="/admin/rezepte/blatt?id={rezept['id']}"><b>{esc(rezept['name'])}</b></a>
                    <small class="vw-klein-block">{esc(zutaten_text) or 'noch keine Zutat'}</small></td>
                <td class="zahl">{zahl_kurz(k['menge'])} {esc(rezept['einheit'])}</td>
                <td class="zahl">{len(k['posten'])}</td>
                <td class="zahl">{geld(k['wareneinsatz'])}</td>
                <td class="zahl">{geld(k['vk_einheit_brutto']) if k['vk_einheit_brutto'] is not None else '–'}
                    <small class="vw-klein-block">je {esc(einheit_name)}</small></td>
                <td><a class="button" href="/admin/rezepte/blatt?id={rezept['id']}">Rezeptblatt</a></td>
            </tr>""")
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.kalk_kopf('Rezepte', 'Jede kalkulierte Sorte ist hier ein Rezept – zum Nachschlagen, Umrechnen und Ausdrucken.',
                        '<a class="button primary" href="/admin/kalkulation/rezept?id=neu">+ Neue Sorte</a>', aktiv='rezepte')}
        <section class="vw-karte">
            {suchfeld("rezeptSuche", "Rezept oder Zutat suchen", "#rezeptListe tr[data-suche]", einheit="Rezepte",
                      titel_wahl="td:first-child b", unter_wahl="td:first-child small") if len(daten) > 5 else ""}
            <div class="vw-tabelle-wrap"><table class="vw-tabelle">
                <thead><tr><th>Sorte</th><th class="zahl">Menge</th><th class="zahl">Zutaten</th>
                <th class="zahl">Wareneinsatz</th><th class="zahl">Mindestpreis</th><th></th></tr></thead>
                <tbody id="rezeptListe">{''.join(zeilen) or '<tr><td colspan="6"><p class="vw-leer">Noch kein Rezept. Leg in der Kalkulation eine Sorte an und trag die Zutaten ein.</p></td></tr>'}</tbody>
            </table></div>
        </section>
        """
        self.admin_seite("Rezepte", body)

    def show_rezeptblatt(self, query=None):
        """Produktionszettel: Zutaten auf eine beliebige Chargengroesse umgerechnet."""
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        kennung = self.query_text(query, "id")
        rezept, zutaten = rezept_laden(int(kennung) if kennung.isdigit() else -1)
        if not rezept:
            return self.redirect("/admin/rezepte?error=" + quote_plus("Dieses Rezept gibt es nicht mehr."))
        k = rezept_rechnen(rezept, zutaten)
        einheit_name = BASIS_NAME.get(rezept["einheit"], rezept["einheit"])

        wunsch_roh = self.query_text(query, "menge")
        wunsch = parse_decimal(wunsch_roh, 0) if wunsch_roh else 0
        basis_menge = k["menge"] or 0
        if wunsch > 0 and basis_menge > 0:
            faktor = wunsch / basis_menge
            ziel_menge = wunsch
        else:
            faktor, ziel_menge = 1.0, basis_menge

        zeilen = []
        for p in k["posten"]:
            menge_neu = (p["menge"] or 0) * faktor
            kosten_neu = (p["kosten"] * faktor) if p["kosten"] is not None else None
            zeilen.append(f"""
            <tr>
                <td><b>{esc(p['name'])}</b>{f'<small class="vw-klein-block">{esc(p["gebinde"])}</small>' if p['gebinde'] else ''}</td>
                <td class="zahl"><b>{zahl_kurz(menge_neu)} {esc(einheit_text(p['einheit']))}</b></td>
                <td class="zahl">{geld(kosten_neu) if kosten_neu is not None else '–'}</td>
            </tr>""")

        stufen = []
        for wert in sorted({basis_menge, basis_menge * 2, basis_menge * 4, 10, 20, 50}):
            if wert <= 0:
                continue
            aktiv = abs(wert - ziel_menge) < 0.001
            stufen.append(f'<a class="button{" primary" if aktiv else ""}" '
                           f'href="/admin/rezepte/blatt?id={rezept["id"]}&menge={zahl_kurz(wert).replace(",", ".")}">'
                           f'{zahl_kurz(wert)} {esc(rezept["einheit"])}</a>')

        wareneinsatz_neu = k["wareneinsatz"] * faktor
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf(rezept['name'], f'Rezeptblatt · Grundrezept {zahl_kurz(basis_menge)} {esc(rezept["einheit"])}',
                    '<a class="button" href="/admin/rezepte">Alle Rezepte</a>'
                    f'<a class="button" href="/admin/kalkulation/rezept?id={rezept["id"]}">Kalkulation</a>'
                    '<button class="button" type="button" onclick="window.print()">Drucken</button>')}
        <section class="vw-karte inv-nicht-drucken">
            <h3>Auf welche Menge?</h3>
            <div class="vw-knopfreihe">{''.join(stufen)}</div>
            <form method="get" action="/admin/rezepte/blatt" class="vw-inline-form">
                <input type="hidden" name="id" value="{rezept['id']}">
                <label>Eigene Menge<input name="menge" inputmode="decimal" value="{zahl_kurz(ziel_menge)}"></label>
                <span class="vw-klein">{esc(rezept['einheit'])}</span>
                <button class="primary" type="submit">Umrechnen</button>
            </form>
        </section>
        <section class="vw-karte">
            <h2 class="rezept-druck-titel">{esc(rezept['name'])}</h2>
            <p class="vw-klein">Für <b>{zahl_kurz(ziel_menge)} {esc(rezept['einheit'])}</b>
            {f'· das {faktor_text(faktor)} des Grundrezepts' if abs(faktor - 1) > 0.001 else '· Grundrezept'}
            {f'· {zahl_kurz((rezept["portionen"] or 0) * faktor)} Portionen' if rezept['portionen'] else ''}</p>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle">
                <thead><tr><th>Zutat</th><th class="zahl">Menge</th><th class="zahl">Kosten</th></tr></thead>
                <tbody>{''.join(zeilen) or '<tr><td colspan="3"><p class="vw-leer">Für dieses Rezept ist noch keine Zutat eingetragen.</p></td></tr>'}</tbody>
                <tfoot><tr><td><b>Wareneinsatz</b></td><td class="zahl"></td><td class="zahl"><b>{geld(wareneinsatz_neu)}</b></td></tr></tfoot>
            </table></div>
            {f'<p class="vw-klein vw-rot">Noch nicht vollständig: {esc(", ".join(k["probleme"][:3]))}</p>' if k['probleme'] else ''}
            {f'<p class="vw-klein"><b>Notiz:</b> {esc(rezept["notiz"])}</p>' if rezept['notiz'] else ''}
            <p class="vw-klein">Wareneinsatz je {esc(einheit_name)}: {geld(k['einsatz_je_einheit']) if k['einsatz_je_einheit'] is not None else '–'}
            · Mindestpreis brutto je {esc(einheit_name)}: {geld(k['vk_einheit_brutto']) if k['vk_einheit_brutto'] is not None else '–'}
            (Zielfaktor {faktor_text(k['ziel_faktor'])})</p>
        </section>
        """
        self.admin_seite(rezept["name"], body)

    def show_kalk_preise(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        suche = self.query_text(query, "q")
        nur_ohne = self.query_text(query, "filter") == "ohne"
        con = db()
        produkte = con.execute(
            "SELECT id, name, package_size, source, artikelnummer, einkaufspreis, inhalt_menge, inhalt_einheit, preis_stand "
            "FROM products WHERE active=1 ORDER BY name COLLATE NOCASE"
        ).fetchall()
        con.close()
        if suche:
            produkte = suche_filter(produkte, suche,
                                    lambda p: f"{p['name']} {p['package_size'] or ''} {p['source']} {p['artikelnummer'] or ''}")
        ohne_preis = [p for p in produkte if p["einkaufspreis"] is None]
        if nur_ohne:
            produkte = ohne_preis

        zeilen = []
        for p in produkte[:400]:
            basis_preis, basis = produkt_basispreis(p)
            je_basis = f'{geld(basis_preis)} / {BASIS_NAME.get(basis, basis or "?")}' if basis_preis is not None else "–"
            zeilen.append(f"""
            <tr data-suche="{esc(" ".join([p['name'] or '', p['package_size'] or '', p['source'] or '', p['artikelnummer'] or '']))}">
                <td><b>{esc(p['name'])}</b><small class="vw-klein-block">{esc(p['package_size'] or '')} · {esc(p['source'] or '')}</small></td>
                <td><input name="nr_{p['id']}" value="{esc(p['artikelnummer'] or '')}" aria-label="Artikelnummer" class="vw-schmal-feld"></td>
                <td><input name="preis_{p['id']}" inputmode="decimal" value="{zahl_kurz(p['einkaufspreis']) if p['einkaufspreis'] is not None else ''}" aria-label="Einkaufspreis" class="vw-schmal-feld"></td>
                <td><input name="inhalt_{p['id']}" inputmode="decimal" value="{zahl_kurz(p['inhalt_menge']) if p['inhalt_menge'] else ''}" aria-label="Inhalt" class="vw-schmal-feld">
                    {einheit_auswahl(f"einheit_{p['id']}", p['inhalt_einheit'] or 'kg')}</td>
                <td class="zahl">{je_basis}<small class="vw-klein-block">{esc(p['preis_stand'] or '')}</small></td>
            </tr>""")

        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.kalk_kopf('Einkaufspreise', f'{len(ohne_preis)} von {len(produkte) if not nur_ohne else len(ohne_preis)} angezeigten Produkten haben noch keinen Preis.', '', 'preise')}
        <section class="vw-karte vw-schmal">
            <h3>Preisliste hochladen</h3>
            <p>Das läuft jetzt über <a href="/admin/preisliste"><b>Sortiment → Preisliste</b></a>: Dort wählst du den Händler,
            bekannte Artikel bekommen den neuen Preis, unbekannte kannst du direkt anlegen.</p>
            <p><a class="button primary" href="/admin/preisliste">Preisliste einlesen</a>
            <a class="button" href="/admin/kalkulation/preise/vorlage.csv">⬇ Musterdatei herunterladen</a></p>
            <p class="vw-klein">Die Datei braucht eine Spalte mit dem Preis und eine mit Artikelnummer oder Produktname –
            wie die Spalten heißen, ist egal (Preis, EK, Einkaufspreis … / Artikelnummer, Artikel-Nr, Bezeichnung …).
            Zugeordnet wird zuerst über die Artikelnummer, sonst über den Produktnamen. Eine Spalte Inhalt oder Gebinde wird mitgenommen.</p>
        </section>
        <section class="vw-karte">
            <form method="get" action="/admin/kalkulation/preise" class="vw-inline-form">
                <label class="vw-wachsen">Suchen<input id="preiseSuche" name="q" value="{esc(suche)}" autocomplete="off" placeholder="Produkt, Händler oder Artikelnummer"></label>
                <button class="button" type="submit">Suchen</button>
                <a class="button" href="/admin/kalkulation/preise?filter={'' if nur_ohne else 'ohne'}">{'Alle zeigen' if nur_ohne else 'Nur ohne Preis'}</a>
            </form>
            <form method="post" action="/admin/kalkulation/preise/speichern">
                <table class="vw-tabelle">
                    <thead><tr><th>Produkt</th><th>Artikelnr.</th><th>Preis je Gebinde</th><th>Inhalt je Gebinde</th><th class="zahl">ergibt</th></tr></thead>
                    <tbody id="preiseListe">{''.join(zeilen) or '<tr><td colspan="5"><p class="vw-leer">Keine Produkte gefunden.</p></td></tr>'}</tbody>
                </table>
                <div class="vw-knopfreihe"><button class="primary" type="submit">Änderungen speichern</button></div>
            </form>
            {f'<p class="vw-klein">Es werden die ersten 400 Treffer angezeigt – nutze die Suche, um gezielt zu arbeiten.</p>' if len(produkte) > 400 else ''}
            <p class="vw-klein vw-suche-treffer" id="preiseTreffer" aria-live="polite"></p>
        </section>
        <script>
        document.addEventListener('DOMContentLoaded', function () {{
          var feld = document.getElementById('preiseSuche');
          var treffer = document.getElementById('preiseTreffer');
          if (!feld || !window.opSuche) return;
          // filtert schon beim Tippen; der Knopf "Suchen" sucht zusaetzlich auf dem Server,
          // weil die Seite nur die ersten 400 Produkte zeigt
          window.opSuche.verbinden({{
            feld: feld,
            zeilen: function () {{ return document.querySelectorAll('#preiseListe tr[data-suche]'); }},
            zeilenWahl: '#preiseListe tr[data-suche]:not([hidden])',
            titelWahl: 'td:first-child b',
            unterWahl: 'td:first-child small',
            zaehler: function (sichtbar, gesamt, gefiltert) {{
              if (treffer) treffer.textContent = gefiltert ? (sichtbar + ' von ' + gesamt + ' Produkten') : '';
            }}
          }});
        }});
        </script>
        """
        self.admin_seite("Einkaufspreise", body)

    # ---------------------------------------------------------- Kalkulation: Formulare
    def handle_kalk_einstellungen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        faktor = parse_decimal(self.form_value(form, "faktor"), 0)
        if faktor < 1:
            return self.redirect("/admin/kalkulation?error=" + quote_plus("Bitte einen Faktor ab 1 eintragen."))
        kalk_standardfaktor_speichern(faktor)
        self.redirect("/admin/kalkulation?msg=" + quote_plus(f"Standardfaktor auf {zahl_kurz(faktor)} gesetzt."))

    def handle_kalk_rezept(self, aktion):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        uid = unternehmen_jetzt()
        con = db()
        try:
            if aktion == "neu":
                name = self.form_value(form, "name").strip()
                if not name:
                    return self.redirect("/admin/kalkulation/rezept?id=neu&error=" + quote_plus("Bitte einen Namen eintragen."))
                cur = con.execute(
                    "INSERT INTO rezepte (name, menge, einheit, portionen, created_at, unternehmen_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (name, max(0.0001, parse_decimal(self.form_value(form, "menge"), 1)),
                     self.form_value(form, "einheit") or "l",
                     parse_decimal(self.form_value(form, "portionen"), 0), berlin_now().isoformat(timespec="seconds"), uid))
                neu_id = cur.lastrowid
                con.commit()
                return self.redirect(f"/admin/kalkulation/rezept?id={neu_id}&msg=" + quote_plus("Sorte angelegt – jetzt die Zutaten eintragen."))

            rezept_id = self.form_value(form, "rezept_id")
            rezept_id = int(rezept_id) if str(rezept_id).isdigit() else 0
            if not con.execute("SELECT 1 FROM rezepte WHERE id=? AND unternehmen_id=?", (rezept_id, uid)).fetchone():
                return self.redirect("/admin/kalkulation?error=" + quote_plus("Diese Sorte gibt es nicht."))
            if aktion == "loeschen":
                benutzt = con.execute("SELECT r.name FROM rezept_zutaten z JOIN rezepte r ON r.id=z.rezept_id WHERE z.unterrezept_id=? AND z.unternehmen_id=? LIMIT 1",
                                      (rezept_id, uid)).fetchone()
                if benutzt:
                    return self.redirect(f"/admin/kalkulation/rezept?id={rezept_id}&error=" + quote_plus(f"Diese Sorte ist Zutat in „{benutzt['name']}“ und lässt sich erst löschen, wenn sie dort entfernt ist."))
                con.execute("DELETE FROM rezept_zutaten WHERE rezept_id=? AND unternehmen_id=?", (rezept_id, uid))
                con.execute("DELETE FROM rezepte WHERE id=? AND unternehmen_id=?", (rezept_id, uid))
                con.commit()
                return self.redirect("/admin/kalkulation?msg=" + quote_plus("Sorte gelöscht."))
            if aktion in ("preis", "shop"):          # AP09: Verkaufspreis bewusst übernehmen / Shop-Produkt verknüpfen
                try:
                    with dbk.transaktion(con):
                        if aktion == "shop":
                            wahl = self.form_value(form, "shop_produkt_id").strip()
                            kalk.shop_verknuepfen(con, uid, rezept_id, int(wahl) if wahl.isdigit() else None)
                            text = "Verknüpfung gespeichert."
                        else:
                            kalk.preis_uebernehmen(con, uid, rezept_id, parse_decimal(self.form_value(form, "neu_preis"), 0), self.ap02_wer(),
                                                   grund=self.form_value(form, "grund").strip()[:200] or "Empfehlung der Kalkulation",
                                                   shop_mit=bool(self.form_value(form, "shop_mit")), kennung=self.form_value(form, "kennung"))
                            text = "Verkaufspreis übernommen und in der Änderungshistorie festgehalten."
                except kalk.KalkFehler as fehler:
                    return self.redirect(f"/admin/kalkulation/rezept?id={rezept_id}&error=" + quote_plus(str(fehler)))
                return self.redirect(f"/admin/kalkulation/rezept?id={rezept_id}&msg=" + quote_plus(text))

            faktor_roh = self.form_value(form, "faktor").strip()
            menge_auto = 1 if self.form_value(form, "menge_auto") else 0
            neuer_vk = parse_decimal(self.form_value(form, "verkaufspreis"), 0)
            alt = con.execute("SELECT verkaufspreis FROM rezepte WHERE id=? AND unternehmen_id=?", (rezept_id, uid)).fetchone()
            with dbk.transaktion(con):
                if neuer_vk and abs(neuer_vk - (alt["verkaufspreis"] or 0)) > 0.0049:     # von Hand geänderter Verkaufspreis: nachvollziehbar festhalten
                    kalk.preis_uebernehmen(con, uid, rezept_id, neuer_vk, self.ap02_wer(), grund="von Hand geändert")
                con.execute(
                    """UPDATE rezepte SET name=?, menge=?, einheit=?, portionen=?, verkaufspreis=?, mwst=?, faktor=?, menge_auto=? WHERE id=? AND unternehmen_id=?""",
                    (self.form_value(form, "name").strip() or "Ohne Namen",
                     max(0.0001, parse_decimal(self.form_value(form, "menge"), 1)),
                     self.form_value(form, "einheit") or "l",
                     parse_decimal(self.form_value(form, "portionen"), 0),
                     neuer_vk,
                     parse_decimal(self.form_value(form, "mwst"), 7),
                     parse_decimal(faktor_roh, 0) or None,
                     menge_auto,
                     rezept_id, uid))
                kalk.stand_aktualisieren(con, uid, rezept_id)
            self.redirect(f"/admin/kalkulation/rezept?id={rezept_id}&msg=" + quote_plus("Gespeichert."))
        finally:
            con.close()

    def handle_kalk_zutat(self, aktion):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        uid = unternehmen_jetzt()
        rezept_id = self.form_value(form, "rezept_id")
        rezept_id = int(rezept_id) if str(rezept_id).isdigit() else 0
        zutat_id = self.form_value(form, "zutat_id")
        zutat_id = int(zutat_id) if str(zutat_id).isdigit() else 0
        con = db()
        try:
            if not con.execute("SELECT 1 FROM rezepte WHERE id=? AND unternehmen_id=?", (rezept_id, uid)).fetchone():
                return self.redirect("/admin/kalkulation?error=" + quote_plus("Diese Sorte gibt es nicht."))
            ziel = f"/admin/kalkulation/rezept?id={rezept_id}"
            try:
                with dbk.transaktion(con):
                    if aktion == "loeschen":
                        con.execute("DELETE FROM rezept_zutaten WHERE id=? AND rezept_id=? AND unternehmen_id=?", (zutat_id, rezept_id, uid))
                    else:
                        menge = parse_decimal(self.form_value(form, "menge"), 0)
                        einheit = self.form_value(form, "einheit") or "kg"
                        if zutat_id:
                            zeile = con.execute("SELECT product_id, unterrezept_id FROM rezept_zutaten WHERE id=? AND rezept_id=? AND unternehmen_id=?", (zutat_id, rezept_id, uid)).fetchone()
                            if not zeile:
                                return self.redirect(ziel + "&error=" + quote_plus("Diese Zutat gibt es nicht."))
                            if menge <= 0:
                                return self.redirect(ziel + "&error=" + quote_plus("Bitte eine Menge größer als null angeben."))
                            kalk.zutat_pruefen(con, uid, rezept_id, zeile["product_id"], zeile["unterrezept_id"], einheit)
                            con.execute("UPDATE rezept_zutaten SET menge=?, einheit=? WHERE id=? AND rezept_id=? AND unternehmen_id=?",
                                        (menge, einheit, zutat_id, rezept_id, uid))
                        else:
                            produkt_id = self.form_value(form, "product_id").strip()
                            unter_id = self.form_value(form, "unterrezept_id").strip()
                            if menge <= 0 or not (produkt_id.isdigit() or unter_id.isdigit()):
                                return self.redirect(ziel + "&error=" + quote_plus("Bitte Artikel (oder Unterrezept) und Menge angeben."))
                            kalk.zutat_pruefen(con, uid, rezept_id, int(produkt_id) if produkt_id.isdigit() else None,
                                               int(unter_id) if unter_id.isdigit() and not produkt_id.isdigit() else None, einheit)
                            con.execute("INSERT INTO rezept_zutaten (rezept_id, product_id, unterrezept_id, menge, einheit, unternehmen_id) VALUES (?, ?, ?, ?, ?, ?)",
                                        (rezept_id, int(produkt_id) if produkt_id.isdigit() else None,
                                         int(unter_id) if (unter_id.isdigit() and not produkt_id.isdigit()) else None, menge, einheit, uid))
                    kalk.stand_aktualisieren(con, uid, rezept_id)
            except kalk.KalkFehler as fehler:
                return self.redirect(ziel + "&error=" + quote_plus(str(fehler)))
            self.redirect(ziel)
        finally:
            con.close()

    def handle_kalk_preise_import(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        datei = form.get("datei")
        datei = datei[0] if isinstance(datei, list) else datei
        if not isinstance(datei, UploadedFile) or not datei.content:
            return self.redirect("/admin/kalkulation/preise?error=" + quote_plus("Bitte eine Datei auswählen."))
        try:
            zeilen = preisliste_zeilen_lesen(datei)
            gesetzt, offen = preisliste_uebernehmen(zeilen)
        except Exception as fehler:
            return self.redirect("/admin/kalkulation/preise?error=" + quote_plus(str(fehler)[:200]))
        meldung = f"{gesetzt} Preise übernommen."
        if offen:
            beispiele = ", ".join(offen[:5])
            meldung += f" {len(offen)} Zeilen ohne passendes Produkt: {beispiele}" + (" …" if len(offen) > 5 else "")
        self.redirect("/admin/kalkulation/preise?msg=" + quote_plus(meldung[:400]))

    def handle_kalk_preise_speichern(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        if not self.darf("einkaufspreise.sehen"):
            return self.redirect("/admin/kalkulation/preise?error=" + quote_plus("Für Einkaufspreise fehlt die Berechtigung."))
        form = self.read_form()
        heute = berlin_now().date().isoformat()
        con = db()
        geaendert = 0
        abgelehnt = []
        wer = self.ap02_wer()
        for schluessel in list(form.keys()):
            if not schluessel.startswith("preis_"):
                continue
            kennung = schluessel[6:]
            if not kennung.isdigit():
                continue
            pid = int(kennung)
            alt = con.execute("SELECT einkaufspreis, inhalt_menge, inhalt_einheit, artikelnummer, preis_stand FROM products WHERE id=? AND unternehmen_id=?", (pid, unternehmen_jetzt())).fetchone()
            if not alt:
                continue
            preis_roh = self.form_value(form, schluessel).strip()
            preis = parse_decimal(preis_roh, 0) if preis_roh else None
            inhalt = parse_decimal(self.form_value(form, f"inhalt_{pid}"), 0)
            einheit = self.form_value(form, f"einheit_{pid}") or alt["inhalt_einheit"] or "kg"
            nummer = self.form_value(form, f"nr_{pid}").strip()
            neu_preis = preis if preis else None
            if (neu_preis != alt["einkaufspreis"] or (inhalt and inhalt != alt["inhalt_menge"])
                    or einheit != (alt["inhalt_einheit"] or "") or nummer != (alt["artikelnummer"] or "")):
                produkt = con.execute("SELECT source FROM products WHERE id=? AND unternehmen_id=?", (pid, unternehmen_jetzt())).fetchone()
                try:
                    haendlerpreis_setzen(con, pid, produkt["source"] if produkt else "Unbekannt", nummer or None,
                                         neu_preis, inhalt or alt["inhalt_menge"], einheit, heute,
                                         benutzer=wer, herkunft="kalkulation")
                    geaendert += 1
                except ValueError as fehler:
                    abgelehnt.append(str(fehler))
        con.commit()
        con.close()
        meldung = f"{geaendert} Produkte aktualisiert."
        if abgelehnt:
            meldung += f" {len(abgelehnt)} nicht übernommen: " + "; ".join(abgelehnt[:2])
        self.redirect("/admin/kalkulation/preise?msg=" + quote_plus(meldung[:400]))

    # =================================================================
    #   PREISLISTE EINES HÄNDLERS EINLESEN
    # =================================================================
    def show_preisliste(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        haendler_liste = "".join(f'<option value="{esc(h)}"></option>' for h in get_source_names())
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Preisliste einlesen',
                    'Datei vom Händler hochladen: bekannte Artikel bekommen den neuen Preis, unbekannte legst du mit einem Klick an.',
                    '<a class="button" href="/admin/products">Zum Sortiment</a>')}
        <section class="vw-karte vw-schmal">
            <form method="post" action="/admin/preisliste/pruefen" enctype="multipart/form-data" class="vw-formular">
                <datalist id="haendlerListe">{haendler_liste}</datalist>
                <label>Händler *<input name="haendler" list="haendlerListe" required placeholder="z. B. Backring Nord – neuer Name legt einen neuen Händler an"></label>
                <label>CSV- oder Excel-Datei *<input type="file" name="datei" accept=".csv,.xlsx" required></label>
                <label class="vw-schalter"><input type="checkbox" name="neue_anlegen" value="1" checked><span>Unbekannte Artikel zum Anlegen vorschlagen</span></label>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Datei prüfen</button></div>
            </form>
            <p><a class="button" href="/admin/kalkulation/preise/vorlage.csv">⬇ Musterdatei herunterladen</a></p>
            <p class="vw-klein">Erkannt werden Spalten für Artikelnummer, Bezeichnung, Inhalt und Preis – egal wie sie genau heißen.
            Gespeichert wird nichts, bevor du die Vorschau bestätigt hast.</p>
        </section>
        """
        self.admin_seite("Preisliste einlesen", body)

    def handle_preisliste_pruefen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        haendler = self.form_value(form, "haendler").strip()
        datei = form.get("datei")
        datei = datei[0] if isinstance(datei, list) else datei
        if not haendler:
            return self.redirect("/admin/preisliste?error=" + quote_plus("Bitte den Händler angeben."))
        if not isinstance(datei, UploadedFile) or not datei.content:
            return self.redirect("/admin/preisliste?error=" + quote_plus("Bitte eine Datei auswählen."))
        try:
            zeilen = preisliste_zeilen_lesen(datei)
            vorgaenge = preisliste_pruefen(zeilen, haendler)
        except Exception as fehler:
            return self.redirect("/admin/preisliste?error=" + quote_plus(str(fehler)[:200]))
        if not vorgaenge:
            return self.redirect("/admin/preisliste?error=" + quote_plus("In der Datei stand keine verwertbare Zeile."))
        token = import_speichern({
            "haendler": haendler,
            "dateiname": datei.filename or "preisliste",
            "neue_anlegen": bool(self.form_value(form, "neue_anlegen")),
            "vorgaenge": vorgaenge,
        })
        self.redirect(f"/admin/preisliste/vorschau?token={token}")

    def show_preisliste_vorschau(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        daten = import_laden(self.query_text(query, "token"))
        if not daten:
            return self.redirect("/admin/preisliste?error=" + quote_plus("Die Vorschau ist abgelaufen. Bitte die Datei noch einmal hochladen."))
        token = self.query_text(query, "token")
        haendler = daten["haendler"]
        vorgaenge = daten["vorgaenge"]
        sicher = [v for v in vorgaenge if v["art"] in ("preis", "verknuepfen")]
        fragen = [v for v in vorgaenge if v["art"] == "frage"]
        neue = [v for v in vorgaenge if v["art"] == "neu"]

        def zeile_text(v):
            return (f'<b>{esc(v["name"])}</b>'
                    + (f'<small class="vw-klein-block">Artikelnr. {esc(v["artikelnummer"])}</small>' if v["artikelnummer"] else "")
                    + f'<small class="vw-klein-block">{zahl_kurz(v["menge"])} {esc(v["einheit"])} · {geld(v["preis"])}</small>')

        def such_text(v):
            return " ".join([v["name"] or "", v["artikelnummer"] or "", str(v["einheit"] or ""), v.get("treffer") or ""])

        sicher_zeilen = "".join(
            f'<tr data-suche="{esc(such_text(v))}"><td>{zeile_text(v)}</td><td>{"Preis aktualisieren" if v["art"] == "preis" else "neu verknüpfen"}'
            f'<small class="vw-klein-block">{esc(v["treffer"])}</small></td></tr>' for v in sicher)

        frage_zeilen = []
        for v in fragen:
            optionen = "".join(
                f'<option value="{k["id"]}">{esc(k["name"])} · {esc(k["gebinde"] or "")} ({int(k["wert"] * 100)} % ähnlich)</option>'
                for k in v["kandidaten"])
            frage_zeilen.append(f"""
            <tr data-suche="{esc(such_text(v))}">
                <td>{zeile_text(v)}</td>
                <td>
                    <select name="wahl_{v['nr']}" class="vw-wachsen">
                        <option value="neu">→ als neues Produkt anlegen</option>
                        {optionen}
                        <option value="skip">→ überspringen</option>
                    </select>
                </td>
            </tr>""")

        neu_zeilen = "".join(
            f'<tr data-suche="{esc(such_text(v))}"><td><label class="vw-haken-zeile"><input type="checkbox" name="neu_{v["nr"]}" value="1" checked> {zeile_text(v)}</label></td></tr>'
            for v in neue)

        body = f"""
        {admin_kopf(f'Vorschau · {esc(haendler)}',
                    f'{esc(daten["dateiname"])} · {len(vorgaenge)} Zeilen gelesen. Gespeichert wird erst beim Übernehmen.')}
        <section class="vw-karte">
            {suchfeld("vorschauSuche", "Artikel in der Liste suchen – Name, Artikelnummer, Zahl", ".vw-tabelle tr[data-suche]", einheit="Zeilen")}
        </section>
        <form method="post" action="/admin/preisliste/uebernehmen">
            <input type="hidden" name="token" value="{esc(token)}">
            <section class="vw-karte">
                <h3>{len(sicher)} eindeutig zugeordnet</h3>
                {f'<div class="vw-tabelle-wrap"><table class="vw-tabelle"><thead><tr><th>Aus der Datei</th><th>Im System</th></tr></thead><tbody>{sicher_zeilen}</tbody></table></div>' if sicher else '<p class="vw-leer">Nichts dabei.</p>'}
            </section>
            <section class="vw-karte">
                <h3>{len(fragen)} Rückfragen</h3>
                <p class="vw-klein">Ähnlicher Name gefunden – aber nicht gleich genug, um es selbst zu entscheiden. Deine Antwort merkt sich das System über die Artikelnummer, die Frage kommt also nur einmal.</p>
                {f'<div class="vw-tabelle-wrap"><table class="vw-tabelle"><thead><tr><th>Aus der Datei</th><th>Ist das …</th></tr></thead><tbody>{"".join(frage_zeilen)}</tbody></table></div>' if fragen else '<p class="vw-leer">Keine offenen Fragen.</p>'}
            </section>
            <section class="vw-karte">
                <h3>{len(neue)} neu anlegen</h3>
                <p class="vw-klein">Diese Artikel kennt das System noch nicht. Sie bekommen eine Hausnummer und sind zunächst nur für Standorte mit Vollsortiment sichtbar.</p>
                {f'<div class="vw-tabelle-wrap"><table class="vw-tabelle"><tbody>{neu_zeilen}</tbody></table></div>' if neue else '<p class="vw-leer">Alles schon im Sortiment.</p>'}
            </section>
            <div class="vw-knopfreihe vw-klebend">
                <button class="primary" type="submit">Jetzt übernehmen</button>
                <a class="button" href="/admin/preisliste">Abbrechen</a>
            </div>
        </form>
        """
        self.admin_seite("Vorschau Preisliste", body)

    def handle_preisliste_uebernehmen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        token = self.form_value(form, "token").strip()
        daten = import_laden(token)
        if not daten:
            return self.redirect("/admin/preisliste?error=" + quote_plus("Die Vorschau ist abgelaufen. Bitte noch einmal hochladen."))
        if not self.darf("einkaufspreise.sehen"):
            return self.redirect("/admin/preisliste?error=" + quote_plus("Für Einkaufspreise fehlt die Berechtigung."))
        haendler = daten["haendler"]
        heute = berlin_now().date().isoformat()
        con = db()
        wer = self.ap02_wer()
        aktualisiert = verknuepft = angelegt = uebersprungen = 0
        for v in daten["vorgaenge"]:
            art, pid = v["art"], v["product_id"]
            if art == "frage":
                wahl = self.form_value(form, f"wahl_{v['nr']}", "neu")
                if wahl == "skip":
                    uebersprungen += 1
                    continue
                if wahl.isdigit():
                    pid, art = int(wahl), "verknuepfen"
                else:
                    art = "neu"
            if art == "neu":
                if not daten.get("neue_anlegen") or not self.form_value(form, f"neu_{v['nr']}"):
                    uebersprungen += 1
                    continue
                gebinde = v["gebinde"] or f'{zahl_kurz(v["menge"])} {v["einheit"].upper()}'
                cur = con.execute(
                    "INSERT INTO products (name, package_size, category, source, visible_to, created_at, artikelnummer, "
                    "inhalt_menge, inhalt_einheit, unternehmen_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (v["name"], gebinde, "Allgemein", haendler, NO_LOCATIONS_KEY,
                     berlin_now().isoformat(timespec="seconds"), hausnummer_erzeugen(con), v["menge"], v["einheit"],
                     unternehmen_jetzt()),
                )
                pid = cur.lastrowid
                angelegt += 1
            elif art == "verknuepfen":
                verknuepft += 1
            else:
                aktualisiert += 1
            if pid:
                try:
                    haendlerpreis_setzen(con, pid, haendler, v["artikelnummer"], v["preis"], v["menge"], v["einheit"],
                                         heute, benutzer=wer, herkunft="preisliste")
                except ValueError:
                    uebersprungen += 1
        con.commit()
        con.close()
        try:
            os.remove(os.path.join(IMPORT_DIR, f"{os.path.basename(token)}.json"))
        except OSError:
            pass
        ensure_category("Allgemein")
        meldung = (f"{aktualisiert} Preise aktualisiert, {verknuepft} Artikel neu verknüpft, "
                   f"{angelegt} Produkte angelegt" + (f", {uebersprungen} übersprungen" if uebersprungen else "") + ".")
        self.redirect("/admin/products?msg=" + quote_plus(meldung))

    # =================================================================
    #   BUCHHALTUNG (neu): Übersicht · Bank · Belege · Lieferanten · Export · Einstellungen
    # =================================================================
    def bh_kopf(self, aktiv, unter="", aktionen="", monat=None):
        m = f"?monat={monat}" if monat else ""
        reiter = [
            ("uebersicht", "Übersicht", f"/admin/buchhaltung{m}"),
            ("auszuege", "Kontoauszüge", "/admin/buchhaltung/auszuege"),
            ("bank", "Bankbewegungen", f"/admin/buchhaltung/bank{m}"),
            ("belege", "Belege", f"/admin/buchhaltung/belege{m}"),
            ("vorschlaege", "Zuordnungsvorschläge", f"/admin/buchhaltung/vorschlaege{m}"),
            ("fehlend", "Fehlende Belege", f"/admin/buchhaltung/fehlend{m}"),
            ("lieferanten", "Lieferanten", f"/admin/buchhaltung/lieferanten{m}"),
            ("ablage", "Belegablage", "/admin/buchhaltung/ablage"),
            ("export", "Steuerberaterexport", f"/admin/buchhaltung/export{m}"),
        ]
        zahnrad = ('<a class="button bh-zahnrad" href="/admin/buchhaltung/einstellungen" aria-label="Einstellungen und Postfächer" title="Postfächer und Einstellungen">'
                   '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg></a>')
        leiste = self.bh_monat_leiste(self.path.split("?")[0], monat) if monat else ""
        return admin_kopf("Buchhaltung", unter, f'<div class="bh-kopf-rechts">{leiste}{aktionen}{zahnrad}</div>', reiter, aktiv)

    def bh_vormonat(self, monat):
        j, m = int(monat[:4]), int(monat[5:])
        return f"{j - (m == 1)}-{12 if m == 1 else m - 1:02d}"

    def bh_summen(self, monat):
        con = bh.db()
        r = con.execute("SELECT COALESCE(SUM(CASE WHEN betrag<0 THEN -betrag END),0) aus, COALESCE(SUM(CASE WHEN betrag>0 THEN betrag END),0) ein FROM buchungen WHERE substr(datum,1,7)=?", (monat,)).fetchone()
        con.close()
        return r["aus"], r["ein"]

    def bh_veraenderung(self, jetzt_wert, vorher, mehr_ist_gut):
        if not vorher or not jetzt_wert:
            return '<span class="bh-trend">noch kein Vergleich</span>'
        p = round((jetzt_wert / vorher - 1) * 100)
        gut = (p >= 0) == mehr_ist_gut
        return f'<span class="bh-trend {"gut" if gut else "schlecht"}">{p:+d} % zum Vormonat</span>'

    def bh_pruefpunkte(self, monat):
        """Die Liste „Das solltest du dir ansehen“: (farbe, titel, unterzeile, link, knopf)"""
        punkte = []
        con = bh.db()
        offen = con.execute("SELECT * FROM buchungen WHERE substr(datum,1,7)=? AND status='offen' ORDER BY ABS(betrag) DESC", (monat,)).fetchall()
        vorschlag = con.execute("SELECT COUNT(*) FROM buchungen WHERE substr(datum,1,7)=? AND status='vorschlag'", (monat,)).fetchone()[0]
        unsicher = con.execute("SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall()
        portal = con.execute("SELECT COUNT(*) FROM belege WHERE status='portal'").fetchone()[0]
        neu = con.execute("SELECT COUNT(*) FROM belege WHERE status='neu' AND sicher=0 AND substr(datum,1,7)=?", (monat,)).fetchone()[0]
        konten = con.execute("SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall()
        # Ausgaben je Gegenpartei: dieser Monat gegen die 3 Monate davor
        m1 = self.bh_vormonat(monat)
        m2 = self.bh_vormonat(m1)
        m3 = self.bh_vormonat(m2)
        summen = {}
        for r in con.execute("SELECT gegenpartei, substr(datum,1,7) m, -SUM(betrag) s FROM buchungen WHERE betrag<0 AND substr(datum,1,7) IN (?,?,?,?) GROUP BY gegenpartei, m", (monat, m1, m2, m3)):
            summen.setdefault(bh.schluessel_text(r["gegenpartei"]), {"name": r["gegenpartei"], "m": {}})["m"][r["m"]] = r["s"]
        frueher = {bh.schluessel_text(r[0]) for r in con.execute("SELECT DISTINCT gegenpartei FROM buchungen WHERE substr(datum,1,7) < ?", (monat,))}
        hat_vormonate = con.execute("SELECT 1 FROM buchungen WHERE substr(datum,1,7) < ? LIMIT 1", (monat,)).fetchone()
        neue = con.execute("SELECT gegenpartei, MIN(datum) d, SUM(betrag) s FROM buchungen WHERE substr(datum,1,7)=? AND betrag<0 GROUP BY gegenpartei", (monat,)).fetchall()
        con.close()
        if offen:
            namen = " · ".join(f"{b['gegenpartei'] or 'Unbekannt'} {bh.betrag_text(abs(b['betrag']))}" for b in offen[:3]) + (" …" if len(offen) > 3 else "")
            punkte.append(("rot", f"{len(offen)} Zahlung(en) ohne Beleg", namen, f"/admin/buchhaltung/bank?monat={monat}&filter=offen", "Belege nachreichen", True))
        if vorschlag:
            punkte.append(("honig", f"{vorschlag} Vorschlag/Vorschläge kurz bestätigen", "Das System hat einen passenden Beleg gefunden, ist sich aber nicht ganz sicher.", f"/admin/buchhaltung/bank?monat={monat}&filter=vorschlag", "Bestätigen", False))
        if unsicher:
            namen = " · ".join(f"„{(b['original_name'] or b['lieferant'] or 'Dokument')[:40]}“" for b in unsicher[:2])
            punkte.append(("honig", f"{len(unsicher)} Dokument(e) – ist das eine Rechnung?", namen, "/admin/buchhaltung/belege#rechnung-frage", "Ansehen", False))
        if neu:
            punkte.append(("honig", f"{neu} Beleg(e) mit unvollständigen Angaben", "Betrag oder Datum konnte nicht sicher gelesen werden.", f"/admin/buchhaltung/belege?monat={monat}&filter=ergaenzen", "Ergänzen", False))
        if portal:
            punkte.append(("honig", f"{portal} Rechnung(en) liegen nur im Kundenportal", "Dort herunterladen und hier hochladen.", "/admin/buchhaltung/belege?filter=portal", "Ansehen", False))
        for eintrag in summen.values():
            jetzt_s = eintrag["m"].get(monat, 0)
            vorher = [eintrag["m"][x] for x in (m1, m2, m3) if x in eintrag["m"]]
            if jetzt_s >= 10000 and len(vorher) >= 2:
                schnitt = sum(vorher) / len(vorher)
                if jetzt_s > 1.6 * schnitt:
                    punkte.append(("blau", f"Ungewöhnlich hoch: {eintrag['name']}", f"{bh.betrag_text(jetzt_s)} in diesem Monat – sonst im Schnitt {bh.betrag_text(round(schnitt))}",
                                   f"/admin/buchhaltung/lieferanten?monat={monat}&l={quote_plus(bh.schluessel_text(eintrag['name']))}", "Ansehen", False))
        if hat_vormonate:
            for r in neue:
                if r["gegenpartei"] and bh.schluessel_text(r["gegenpartei"]) not in frueher:
                    punkte.append(("blau", f"Neuer Empfänger: {r['gegenpartei']}", f"Erste Zahlung am {bh.datum_de(r['d'])} über {bh.betrag_text(abs(r['s']))}",
                                   f"/admin/buchhaltung/bank?monat={monat}&q={quote_plus(r['gegenpartei'])}", "Ansehen", False))
        ende = (datetime.strptime(monat + "-01", "%Y-%m-%d") + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        heute = bh.jetzt().date()
        soll_bis = min(ende.date(), heute - timedelta(days=1))
        if not konten:
            punkte.append(("blau", "Noch kein Kontoauszug hochgeladen", "Ohne Kontoauszug weiß das System nicht, welche Belege fehlen.", "/admin/buchhaltung/bank", "Kontoauszug hochladen", False))
        for k in konten:
            if k["bis"] and k["bis"] < soll_bis.isoformat() and k["bis"][:7] <= monat:
                punkte.append(("blau", f"Kontoauszug {k['name']} fehlt ab {bh.datum_de((datetime.strptime(k['bis'], '%Y-%m-%d') + timedelta(days=1)).date().isoformat())}",
                               f"Letzte Buchung im System: {bh.datum_de(k['bis'])}", "/admin/buchhaltung/bank#auszug", "Kontoauszug hochladen", False))
        return punkte

    # ---------------------------------------------------------- Übersicht
    def show_bh_uebersicht(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        monat = self.bh_monat(query)
        z = bh.monats_zahlen(monat)
        con = bh.db()
        quellen = con.execute("SELECT * FROM quellen ORDER BY name").fetchall()
        letzter = bh.einstellung(con, "letzter_lauf")
        adresse = bh.einstellung(con, "belege_adresse")
        abschluss = con.execute("SELECT * FROM monate WHERE monat=?", (monat,)).fetchone()
        belege_monat = con.execute("SELECT COUNT(*) FROM belege WHERE substr(datum,1,7)=? AND status NOT IN ('ignoriert','doppelt','unsicher')", (monat,)).fetchone()[0]
        eingang = con.execute("SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 6").fetchall()
        auto = con.execute("SELECT COUNT(DISTINCT z.buchung_id) FROM zuordnung z JOIN buchungen b ON b.id=z.buchung_id WHERE substr(b.datum,1,7)=? AND z.art IN ('auto','dauer')", (monat,)).fetchone()[0]
        con.close()
        aus, ein = self.bh_summen(monat)
        aus_v, ein_v = self.bh_summen(self.bh_vormonat(monat))
        erledigt = z["zugeordnet"] + z["kein_beleg"]
        punkte = self.bh_pruefpunkte(monat)
        offen_anzahl = len(punkte)
        auto_quote = round(100 * auto / z["zugeordnet"]) if z["zugeordnet"] else None
        prozent = round(100 * erledigt / z["gesamt"]) if z["gesamt"] else 0
        # Die drei Schritte
        s1_ok = bool(quellen) and belege_monat > 0
        s2_ok = z["gesamt"] > 0 and not (z["offen"] or z["vorschlag"])
        s3_ok = bool(abschluss)
        jetzt_dran = 1 if not s1_ok else (2 if not s2_ok else (3 if not s3_ok else 0))

        def schritt(nr, titel, text, ok, balken=""):
            klasse = "ok" if ok else ("dran" if nr == jetzt_dran else "")
            zusatz = " ✓" if ok else (" – jetzt dran" if nr == jetzt_dran else "")
            return f'<div class="bh-schritt {klasse}"><b>{nr} · {esc(titel)}{zusatz}</b><span>{text}</span>{balken}</div>'
        quellen_text = f"{len(quellen)} Postfach/Postfächer" if quellen else '<a href="/admin/buchhaltung/einstellungen">Postfach verbinden</a>'
        s1 = schritt(1, "Belege sammeln", f"{belege_monat} Belege · {quellen_text}, Uploads und Fotos", s1_ok)
        s2 = schritt(2, "Zuordnen", (f"{erledigt} von {z['gesamt']} Zahlungen erledigt" if z["gesamt"] else "Kontoauszug hochladen"), s2_ok,
                     f'<span class="vw-balken"><span style="width:{prozent}%"></span></span>' if z["gesamt"] else "")
        s3 = schritt(3, "Abschließen", (f"Abgeschlossen am {esc(abschluss['abgeschlossen_am'][:10])}" if abschluss else "Export für DATEV, dann Monat sperren"), s3_ok)
        if s3_ok:
            ueberschrift = "Dieser Monat ist abgeschlossen"
            unter = "Später gefundene Belege landen automatisch in den Nachträgen."
        elif not z["gesamt"] and not belege_monat:
            ueberschrift = "Noch nichts da"
            unter = "Verbinde ein Postfach und lade den Kontoauszug hoch – dann geht es los."
        elif offen_anzahl:
            ueberschrift = "Fast fertig" if prozent >= 80 else "Es gibt etwas zu tun"
            unter = f"Noch {offen_anzahl} Punkt(e), dann kann der Monat zu DATEV"
        else:
            ueberschrift = "Alles erledigt"
            unter = "Der Monat kann exportiert werden."
        punkte_html = "".join(
            f'<div class="bh-punkt"><span class="bh-punkt-farbe {f}"></span><div class="bh-punkt-text"><b>{esc(t)}</b><small>{esc(u)}</small></div>'
            f'<a class="button{" primary" if haupt else ""}" href="{esc(l)}">{esc(k)}</a></div>'
            for f, t, u, l, k, haupt in punkte
        ) or '<p class="vw-leer">Nichts zu tun – alles andere hat das System erledigt. 👍</p>'
        quellen_status = ""
        if quellen:
            fehler = [q for q in quellen if q["letzter_fehler"]]
            quellen_status = (f'Zuletzt abgeholt: {esc(letzter[:16]) if letzter else "noch nie"}'
                              + "".join(f'<span class="bh-quelle-status {"minus" if q["letzter_fehler"] else ""}"><b>{esc(q["name"])}</b>: {esc(q["letzter_status"] or "noch nie abgeholt")}</span>' for q in quellen))
        else:
            quellen_status = "Noch kein Postfach verbunden."
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.bh_lauf_html()}
        {self.bh_kopf('uebersicht', '', '', monat)}
        <section class="vw-karte bh-fortschritt">
            <div class="bh-fortschritt-kopf"><h3>{esc(ueberschrift)}</h3><span>{esc(unter)}</span></div>
            <div class="bh-schritte">{s1}{s2}{s3}</div>
        </section>
        <div class="vw-kennzahlen">
            <div><small>Ausgaben</small><b>{esc(bh.betrag_text(aus))}</b>{self.bh_veraenderung(aus, aus_v, False)}</div>
            <div><small>Einnahmen</small><b>{esc(bh.betrag_text(ein))}</b>{self.bh_veraenderung(ein, ein_v, True)}</div>
            <div><small>Automatisch zugeordnet</small><b>{f"{auto_quote} %" if auto_quote is not None else "–"}</b><span class="bh-trend">{auto} von {z['zugeordnet']} ohne Klick</span></div>
            <div><small>Zu prüfen</small><b class="{'minus' if offen_anzahl else ''}">{offen_anzahl}</b><span class="bh-trend">{'Punkte unten' if offen_anzahl else 'nichts offen'}</span></div>
        </div>
        <div class="bh-zwei">
            <section class="vw-karte bh-haupt">
                <div class="vw-karte-kopf"><h3>Das solltest du dir ansehen</h3></div>
                <div class="bh-punkte">{punkte_html}</div>
            </section>
            <aside class="bh-seite">
                <section class="vw-karte bh-adresse">
                    <small>Deine Belegadresse</small>
                    <b>{esc(adresse) if adresse else '<a href="/admin/buchhaltung/einstellungen#einstellungen">festlegen</a>'}</b>
                    <span>Lieferanten, Team und du schicken Rechnungen einfach hierhin. Fotos gehen über „Beleg fotografieren“ in der App.</span>
                </section>
                <section class="vw-karte">
                    <div class="vw-karte-kopf"><h3>Beleg hinzufügen</h3></div>
                    <button type="button" class="bh-ablage" data-dialog="belegHochladen">PDF oder Foto hochladen</button>
                </section>
                <section class="vw-karte">
                    <div class="vw-karte-kopf"><h3>Zuletzt eingegangen</h3><a class="vw-leise" href="/admin/buchhaltung/belege?filter=zuletzt">alle</a></div>
                    <div class="vw-liste">{''.join(f'<button type="button" class="vw-zeile bh-zeile-knopf" data-bh-ansehen="{b["id"]}"><span><b>{esc(b["lieferant"] or "Unbekannt")}</b><small>{esc(bh.datum_de(b["datum"]) or "ohne Datum")} · {"Rechnung?" if b["status"] == "unsicher" else ("Portal" if b["status"] == "portal" else esc(bh.ARTEN.get(b["art"], "")))}</small></span><b>{esc(bh.betrag_text(b["betrag"])) if b["betrag"] is not None else ""}</b></button>' for b in eingang) or '<p class="vw-leer">Noch nichts.</p>'}</div>
                </section>
                <section class="vw-karte">
                    <div class="vw-karte-kopf"><h3>Postfächer</h3><a class="vw-leise" href="/admin/buchhaltung/einstellungen">verwalten</a></div>
                    <p class="vw-klein">{quellen_status}</p>
                    {self.bh_abholen_knopf(None, 'Jetzt abholen', 'button') if quellen else '<a class="button" href="/admin/buchhaltung/einstellungen">+ Postfach verbinden</a>'}
                </section>
            </aside>
        </div>
        {self.bh_upload_dialog()}
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Buchhaltung", body)

    # ---------------------------------------------------------- Bank
    def show_bh_bank(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        monat = self.bh_monat(query)
        filt = self.query_text(query, "filter") or "alle"
        suche = self.query_text(query, "q")
        con = bh.db()
        konten = con.execute("SELECT k.*, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id ORDER BY k.name").fetchall()
        konto_namen = {k["id"]: k["name"] for k in konten}
        buchungen = con.execute("SELECT * FROM buchungen WHERE substr(datum,1,7)=? ORDER BY datum DESC, id DESC", (monat,)).fetchall()
        zuord = {}
        for r in con.execute("SELECT z.buchung_id, b.id, b.lieferant, b.rechnungsnr, b.art, b.bar, b.dauer FROM zuordnung z JOIN belege b ON b.id=z.beleg_id"):
            zuord.setdefault(r["buchung_id"], []).append(r)
        vorschlaege = {r["id"]: r for r in con.execute("SELECT * FROM belege WHERE id IN (SELECT vorschlag_id FROM buchungen WHERE vorschlag_id IS NOT NULL)")}
        con.close()
        if suche:
            buchungen = suche_filter(buchungen, suche,
                                     lambda b: f"{b['gegenpartei']} {b['zweck']} {bh.betrag_text(b['betrag'])}")
        z = {"alle": len(buchungen)}
        for bu in buchungen:
            z[bu["status"]] = z.get(bu["status"], 0) + 1
        if filt != "alle":
            buchungen = [bu for bu in buchungen if bu["status"] == filt]
        chips = [("alle", f"Alle {z['alle']}"), ("offen", f"Fehlt {z.get('offen', 0)}")]
        if z.get("vorschlag"):
            chips.append(("vorschlag", f"Bitte bestätigen {z['vorschlag']}"))
        chips += [("zugeordnet", f"Beleg da {z.get('zugeordnet', 0)}"), ("kein_beleg", f"Kein Beleg nötig {z.get('kein_beleg', 0)}")]
        q_teil = f"&q={quote_plus(suche)}" if suche else ""
        chips_html = "".join(f'<a class="vw-chip" aria-pressed="{"true" if k == filt else "false"}" href="/admin/buchhaltung/bank?monat={monat}&filter={k}{q_teil}">{esc(t)}</a>' for k, t in chips)
        zeilen = []
        for bu in buchungen:
            waehlbar = bu["status"] != "zugeordnet"
            haken = (f'<input type="checkbox" name="b_{bu["id"]}" value="1" form="bhSammel" data-sammel-haken aria-label="Zahlung auswählen">' if waehlbar else "")
            if bu["status"] == "zugeordnet":
                b0 = zuord.get(bu["id"], [])
                info = '<span class="bh-status da">✓ ' + esc(", ".join((b["rechnungsnr"] or b["lieferant"] or "Beleg") for b in b0)[:40]) + "</span>"
            elif bu["status"] == "vorschlag" and bu["vorschlag_id"] in vorschlaege:
                v = vorschlaege[bu["vorschlag_id"]]
                info = (f'<span class="bh-status frage">Passt {esc(v["rechnungsnr"] or v["lieferant"])}?</span>'
                        f'<form method="post" action="/admin/buchhaltung/buchung/zuordnen" class="vw-inline-form"><input type="hidden" name="buchung_id" value="{bu["id"]}"><input type="hidden" name="beleg_{v["id"]}" value="1"><input type="hidden" name="monat" value="{monat}"><button class="button bh-klein" type="submit">Ja</button></form>')
            elif bu["status"] == "kein_beleg":
                info = '<span class="bh-status grau">kein Beleg nötig</span>'
            else:
                info = '<span class="bh-status fehlt">fehlt</span>'
            zeilen.append(f"""
            <tr class="vw-klickzeile" data-bh-buchung="{bu['id']}">
                <td class="bh-haken">{haken}</td>
                <td>{esc(bh.datum_de(bu['datum'])[:6])}<small class="vw-klein-block">{esc(konto_namen.get(bu['konto_id'], ''))}</small></td>
                <td><b>{esc(bu['gegenpartei'] or '–')}</b><small class="vw-klein-block">{esc(bu['zweck'][:90])}</small></td>
                <td class="zahl {'minus' if bu['betrag'] < 0 else 'plus'}"><b>{esc(bh.betrag_text(bu['betrag']))}</b></td>
                <td class="bh-info">{info}</td>
            </tr>""")
        konten_text = " · ".join(f"{k['name']} bis {bh.datum_de(k['bis'])}" for k in konten if k["bis"]) or "Noch kein Kontoauszug hochgeladen"
        konto_optionen = '<option value="">automatisch (aus der Datei)</option>' + "".join(f'<option value="{esc(k["name"])}">{esc(k["name"])}</option>' for k in konten)
        leer = ("Keine Zahlungen in diesem Monat. Lade oben rechts einen Kontoauszug hoch." if not z["alle"] and not suche
                else "Hier ist nichts – prima." if filt == "offen" else "Keine Treffer.")
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.bh_kopf('bank', esc(konten_text), '<button type="button" class="primary" data-dialog="auszugHochladen" id="auszug">Kontoauszug hochladen</button>', monat)}
        <form method="get" action="/admin/buchhaltung/bank" class="vw-werkzeug bh-filterleiste"><input type="hidden" name="monat" value="{monat}"><input type="hidden" name="filter" value="{esc(filt)}">
            <div class="vw-chips">{chips_html}</div>
            <label class="vw-suche"><span class="sr-only">Suchen</span><input type="search" name="q" value="{esc(suche)}" placeholder="Name oder Betrag"></label></form>
        <div class="vw-tabelle-wrap"><table class="vw-tabelle bh-buchungen">
            <tr><th class="bh-haken"><input type="checkbox" data-sammel-alle aria-label="Alle auswählen"></th><th>Datum</th><th>Empfänger / Zahler</th><th class="zahl">Betrag</th><th>Beleg</th></tr>
            {''.join(zeilen) or f'<tr><td colspan="5" class="vw-leer">{leer}</td></tr>'}
        </table></div>
        <p class="vw-klein">Klick auf eine Zahlung: Beleg zuordnen oder hochladen, beim Lieferanten anfordern oder „kein Beleg nötig“. Mit den Häkchen links kannst du mehrere Zahlungen auf einmal bearbeiten.</p>
        <form method="post" action="/admin/buchhaltung/buchung/sammel" id="bhSammel" class="bh-sammelleiste" data-sammel-leiste hidden>
            <input type="hidden" name="monat" value="{monat}"><input type="hidden" name="filter" value="{esc(filt)}">
            <b><span data-sammel-zahl>0</span> ausgewählt</b>
            <label class="bh-sammel-immer"><input type="checkbox" name="immer" value="1"> Für diese Empfänger immer</label>
            <button class="primary" type="submit" name="aktion" value="kein">Kein Beleg nötig</button>
            <button class="button" type="submit" name="aktion" value="offen">Wieder als fehlend</button>
            <button class="vw-leise" type="button" data-sammel-aufheben>Auswahl aufheben</button>
        </form>
        <dialog class="vw-dialog" id="auszugHochladen">
            <div class="vw-dialog-kopf"><h3>Kontoauszug hochladen</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/buchhaltung/konto/upload" enctype="multipart/form-data" class="vw-formular">
                <label>Datei aus dem Online-Banking<input type="file" name="datei" accept=".xml,.zip,.csv,.txt" required></label>
                <p><a class="button" href="/admin/buchhaltung/bank/vorlage.csv">⬇ Musterdatei herunterladen</a></p>
                <p class="vw-klein">Am besten im Format <b>CAMT.053</b> (XML oder ZIP). CSV geht auch – auch die Abrechnung von PayPal oder der Kreditkarte. Doppelte Zahlungen werden erkannt, überlappende Zeiträume sind also kein Problem.</p>
                <label>Zu welchem Konto?<select name="konto">{konto_optionen}</select></label>
                <label>… oder neues Konto anlegen<input name="konto_neu" placeholder="z. B. PayPal oder Kreditkarte"></label>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Hochladen und abgleichen</button></div>
            </form>
        </dialog>
        {self.bh_upload_dialog()}
        <dialog class="vw-dialog vw-seitenfenster bh-panel" id="bhBuchungPanel"><div id="bhBuchungPanelInhalt"></div></dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Bank", body)

    # ---------------------------------------------------------- Belege
    def show_bh_belege(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        monat = self.bh_monat(query)
        filt = self.query_text(query, "filter") or "alle"
        suche = self.query_text(query, "q")
        con = bh.db()
        belegt = {r["beleg_id"] for r in con.execute("SELECT beleg_id FROM zuordnung")}
        unsicher = con.execute("SELECT * FROM belege WHERE status='unsicher' ORDER BY id DESC").fetchall()
        portal = con.execute("SELECT * FROM belege WHERE status='portal' ORDER BY id DESC").fetchall()
        im_monat = con.execute("SELECT * FROM belege WHERE substr(COALESCE(NULLIF(datum,''), erstellt),1,7)=? AND status NOT IN ('unsicher','portal') ORDER BY COALESCE(NULLIF(datum,''), erstellt) DESC, id DESC", (monat,)).fetchall()
        aussortiert_alle = con.execute("SELECT * FROM belege WHERE status IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 300").fetchall()
        zuletzt = con.execute("SELECT * FROM belege WHERE status NOT IN ('ignoriert','doppelt') ORDER BY id DESC LIMIT 40").fetchall()
        uebersprungen = con.execute("SELECT * FROM uebersprungen WHERE uebernommen=0 ORDER BY id DESC LIMIT 200").fetchall() if filt == "ignoriert" else []  # Sonderansicht Aussortiert
        con.close()
        gueltig = [b for b in im_monat if b["status"] not in ("ignoriert", "doppelt")]
        # Zwei einfache Filter: Art (alle/eingang/ausgang) und Stand (alle/zugeordnet/offen)
        alt_filter = {"eingang": ("eingang", "alle"), "ausgang": ("ausgang", "alle"), "ohne": ("alle", "offen"), "neu": ("alle", "alle")}
        art_f = self.query_text(query, "art") or alt_filter.get(filt, ("alle",))[0]
        stand_f = self.query_text(query, "stand") or (alt_filter.get(filt, ("", "alle"))[1])
        if art_f not in ("alle", "eingang", "ausgang"):
            art_f = "alle"
        if stand_f not in ("alle", "zugeordnet", "offen"):
            stand_f = "alle"
        sonder = filt if filt in ("portal", "ignoriert", "ergaenzen", "zuletzt") else ""

        def ist_zugeordnet(b):
            return b["id"] in belegt or bool(b["bar"])

        def nach_art(liste, a):
            if a == "eingang":
                return [b for b in liste if b["art"] in ("ER", "GS")]
            if a == "ausgang":
                return [b for b in liste if b["art"] == "AR"]
            return list(liste)

        def nach_stand(liste, st):
            if st == "zugeordnet":
                return [b for b in liste if ist_zugeordnet(b)]
            if st == "offen":
                return [b for b in liste if not ist_zugeordnet(b)]
            return list(liste)

        ergaenzen = [b for b in gueltig if b["status"] == "neu" and not b["sicher"]]
        if sonder == "portal":
            zeilen = list(portal)
        elif sonder == "ignoriert":
            zeilen = list(aussortiert_alle)
        elif sonder == "ergaenzen":
            zeilen = ergaenzen
        elif sonder == "zuletzt":
            zeilen = [b for b in zuletzt if b["status"] != "unsicher"]
        else:
            zeilen = nach_stand(nach_art(gueltig, art_f), stand_f)
        if suche:
            zeilen = suche_filter(zeilen, suche, lambda b: " ".join(
                [b["lieferant"], b["rechnungsnr"], b["original_name"], b["mail_betreff"], bh.betrag_text(b["betrag"])]))

        def link(a=None, st=None):
            return f"/admin/buchhaltung/belege?monat={monat}&art={a or art_f}&stand={st or stand_f}"

        def knopf(text, zahl, href, an):
            return f'<a class="bh-seg-knopf" aria-pressed="{"true" if an else "false"}" href="{href}">{esc(text)} <span>{zahl}</span></a>'

        basis_stand = nach_art(gueltig, art_f)
        art_reihe = "".join([
            knopf("Alle Belege", len(nach_stand(gueltig, stand_f)), link("alle"), not sonder and art_f == "alle"),
            knopf("Eingang", len(nach_stand(nach_art(gueltig, "eingang"), stand_f)), link("eingang"), not sonder and art_f == "eingang"),
            knopf("Ausgang", len(nach_stand(nach_art(gueltig, "ausgang"), stand_f)), link("ausgang"), not sonder and art_f == "ausgang"),
        ])
        stand_reihe = "".join([
            knopf("Alle", len(basis_stand), link(st="alle"), not sonder and stand_f == "alle"),
            knopf("✓ Zugeordnet", len(nach_stand(basis_stand, "zugeordnet")), link(st="zugeordnet"), not sonder and stand_f == "zugeordnet"),
            knopf("Ohne Zahlung", len(nach_stand(basis_stand, "offen")), link(st="offen"), not sonder and stand_f == "offen"),
        ])
        hinweise = []
        if ergaenzen:
            hinweise.append(f'<a href="/admin/buchhaltung/belege?monat={monat}&filter=ergaenzen"><b>{len(ergaenzen)}</b> Beleg(e) unvollständig – bitte Betrag oder Datum ergänzen ›</a>')
        if portal:
            hinweise.append(f'<a href="/admin/buchhaltung/belege?monat={monat}&filter=portal"><b>{len(portal)}</b> Rechnung(en) liegen nur im Kundenportal – dort herunterladen ›</a>')
        hinweise_html = f'<div class="bh-hinweise">{"".join(hinweise)}</div>' if hinweise and not sonder else ""
        sonder_titel = {"portal": "Rechnungen, die nur im Kundenportal liegen", "ignoriert": "Aussortiert – keine Rechnungen",
                        "ergaenzen": "Unvollständige Belege – bitte ergänzen", "zuletzt": "Zuletzt eingegangen (alle Monate)"}.get(sonder, "")
        filter_html = (f'<div class="bh-sonder"><a class="button" href="/admin/buchhaltung/belege?monat={monat}">‹ Alle Belege</a><b>{esc(sonder_titel)}</b></div>' if sonder else
                       f'<div class="bh-segmente"><div class="bh-seg" role="group" aria-label="Art">{art_reihe}</div><div class="bh-seg" role="group" aria-label="Zahlung">{stand_reihe}</div></div>')
        frage_html = ""
        if unsicher:
            fragen = "".join(
                f"""<div class="bh-punkt bh-frage-zeile"><label class="bh-haken"><input type="checkbox" name="b_{b['id']}" value="1" form="bhFrageSammel" data-sammel-haken aria-label="Dokument auswählen"></label><div class="bh-punkt-text"><b>{esc(b['original_name'] or 'Dokument')}</b> · {esc(b['lieferant'] or parseaddr(b['mail_von'] or '')[1] or '')}{(' · ' + esc(bh.betrag_text(b['betrag']))) if b['betrag'] is not None else ''}<small>{esc(b['notiz'] or '')}</small></div>
                <button type="button" class="button" data-bh-beleg="{b['id']}">Ansehen</button>
                <form method="post" action="/admin/buchhaltung/beleg/urteil" class="vw-inline-form"><input type="hidden" name="id" value="{b['id']}">
                <button class="primary" type="submit" name="urteil" value="ja">Ja, Rechnung</button><button class="button" type="submit" name="urteil" value="nein">Keine Rechnung</button></form></div>"""
                for b in unsicher)
            frage_html = f"""<section class="vw-karte bh-frage-karte" id="rechnung-frage"><div class="vw-karte-kopf"><h3>Ist das eine Rechnung? ({len(unsicher)})</h3></div>
                <div class="bh-frage-alle"><label class="bh-haken"><input type="checkbox" data-sammel-alle aria-label="Alle auswählen"> Alle auswählen</label>
                <p class="vw-klein">Deine Antwort merkt sich das System für ähnliche Dokumente vom selben Absender. Mit den Häkchen kannst du mehrere auf einmal beantworten.</p></div>{fragen}
                <form method="post" action="/admin/buchhaltung/beleg/urteil-sammel" id="bhFrageSammel" class="bh-sammelleiste" data-sammel-leiste hidden>
                    <b><span data-sammel-zahl>0</span> ausgewählt</b>
                    <button class="primary" type="submit" name="urteil" value="ja">Ja, alles Rechnungen</button>
                    <button class="button" type="submit" name="urteil" value="nein">Keine Rechnungen</button>
                    <button class="vw-leise" type="button" data-sammel-aufheben>Auswahl aufheben</button>
                </form></section>"""
        kacheln = []
        for b in zeilen:
            if b["status"] == "portal":
                status = f'<a class="bh-status frage" href="{esc(b["portal_link"])}" target="_blank" rel="noopener">im Portal öffnen</a>'
            elif b["status"] in ("ignoriert", "doppelt"):
                status = f'<span class="bh-status grau">{esc(bh.STATUS_TEXT.get(b["status"], b["status"]))}</span>'
            elif b["id"] in belegt:
                status = '<span class="bh-status da">✓ Zahlung</span>'
            elif b["bar"]:
                status = '<span class="bh-status da">✓ bar bezahlt</span>'
            elif b["status"] == "neu" and not b["sicher"]:
                status = '<span class="bh-status frage">bitte ergänzen</span>'
            else:
                status = '<span class="bh-status frage">ohne Zahlung</span>'
            endung = os.path.splitext(b["datei"] or "")[1].lower().lstrip(".") or "pdf"
            if endung == "xml":
                bild = '<span class="bh-kachel-ersatz">E-Rechnung<br>(XML)</span>'
            else:
                bild = f'<img src="/admin/buchhaltung/vorschau?id={b["id"]}" alt="" loading="lazy">'
            kacheln.append(f"""
            <button type="button" class="bh-kachel" data-bh-beleg="{b['id']}">
                <span class="bh-kachel-bild">{bild}</span>
                <b class="bh-kachel-name">{esc(b['lieferant'] or 'Unbekannt')}</b>
                <span class="bh-art-text {b['art']}">{esc(bh.ARTEN.get(b['art'], b['art']))}{' · Foto' if endung in ('jpg', 'jpeg', 'png', 'webp', 'heic') else ''}</span>
                <small>{esc(bh.datum_de(b['datum']) or 'ohne Datum')} · {esc(b['rechnungsnr'] or 'ohne Nr.')}{(' · eingegangen ' + esc(bh.datum_de(b['erstellt'][:10]))) if sonder == 'zuletzt' else ''}</small>
                <span class="bh-kachel-fuss"><b>{esc(bh.betrag_text(b['betrag'], b['waehrung']))}</b>{status}</span>
            </button>""")
        anzahl = len(gueltig)
        if sonder == "zuletzt":
            kacheln_hinweis = '<p class="vw-klein">Die 40 zuletzt eingegangenen Belege – egal aus welchem Monat. Eine Rechnung vom Oktober, die erst im November kommt, steht sonst unter Oktober.</p>'
        else:
            kacheln_hinweis = ""
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.bh_lauf_html()}
        {self.bh_kopf('belege', f'{anzahl} Belege in diesem Monat · automatisch benannt (Datum_Art_Lieferant_Nummer_Betrag)', '<button type="button" class="primary" data-dialog="belegHochladen">Beleg hochladen</button>', monat)}
        {frage_html}
        <form method="get" action="/admin/buchhaltung/belege" class="vw-werkzeug bh-filterleiste"><input type="hidden" name="monat" value="{monat}"><input type="hidden" name="art" value="{art_f}"><input type="hidden" name="stand" value="{stand_f}">{f'<input type="hidden" name="filter" value="{sonder}">' if sonder else ''}
            {filter_html}
            <label class="vw-suche"><span class="sr-only">Suchen</span><input type="search" name="q" value="{esc(suche)}" placeholder="Lieferant, Nummer, Betrag"></label></form>
        {hinweise_html}
        {'<p class="vw-klein">Alles, was keine Rechnung ist – automatisch oder von dir aussortiert. Nichts wird gelöscht; ein Klick auf das Dokument und „Wieder aufnehmen“ holt es zurück.</p>' if sonder == 'ignoriert' else ''}
        {self.bh_uebersprungen_html(uebersprungen) if sonder == 'ignoriert' else ''}
        {kacheln_hinweis}
        <div class="bh-kacheln">{''.join(kacheln) or '<p class="vw-leer">Hier ist gerade nichts.</p>'}</div>
        {'' if sonder else f'<p class="bh-fusslinks"><a href="/admin/buchhaltung/belege?filter=zuletzt">Zuletzt eingegangen (alle Monate)</a> · <a href="/admin/buchhaltung/belege?monat={monat}&filter=ignoriert">Aussortiert ansehen</a></p>'}
        {self.bh_upload_dialog()}
        <dialog class="vw-dialog vw-seitenfenster bh-panel" id="bhBelegPanel"><div id="bhBelegPanelInhalt"></div></dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Belege", body)

    # ---------------------------------------------------------- Lieferanten
    def bh_lieferanten_daten(self, jahr):
        con = bh.db()
        belege = con.execute("SELECT * FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','unsicher','portal') AND substr(datum,1,4)=?", (jahr,)).fetchall()
        offen = con.execute("SELECT * FROM buchungen WHERE status='offen' AND betrag<0 AND substr(datum,1,4)=?", (jahr,)).fetchall()
        belegt = {r["beleg_id"] for r in con.execute("SELECT beleg_id FROM zuordnung")}
        gelernt = {r["absender"]: r["urteil"] for r in con.execute("SELECT * FROM gelernt WHERE titel='*'")}
        con.close()
        liste = {}
        for b in belege:
            key = bh.schluessel_text(b["lieferant"] or "unbekannt") or "unbekannt"
            e = liste.setdefault(key, {"key": key, "name": b["lieferant"] or "Unbekannt", "belege": [], "summe": 0, "monate": {}, "fehlt": [], "ohne_zahlung": 0, "mail": ""})
            e["belege"].append(b)
            betrag = b["betrag"] or 0
            e["summe"] += -betrag if b["art"] == "GS" else betrag
            e["monate"][(b["datum"] or "")[:7]] = e["monate"].get((b["datum"] or "")[:7], 0) + betrag
            if b["id"] not in belegt and not b["bar"]:
                e["ohne_zahlung"] += 1
            if not e["mail"] and b["mail_von"]:
                e["mail"] = parseaddr(b["mail_von"])[1]
        for bu in offen:
            treffer = next((e for e in liste.values() if bh.gleicher_lieferant(e["name"], bu["gegenpartei"])), None)
            if treffer is None:
                key = bh.schluessel_text(bu["gegenpartei"] or "unbekannt") or "unbekannt"
                treffer = liste.setdefault(key, {"key": key, "name": bu["gegenpartei"] or "Unbekannt", "belege": [], "summe": 0, "monate": {}, "fehlt": [], "ohne_zahlung": 0, "mail": ""})
            treffer["fehlt"].append(bu)
        for e in liste.values():
            e["immer"] = bool(e["mail"]) and gelernt.get(e["mail"].lower()) == "ja"
        return sorted(liste.values(), key=lambda e: -e["summe"])

    def show_bh_lieferanten(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        monat = self.bh_monat(query)
        jahr = monat[:4]
        suche = self.query_text(query, "q")
        alle = self.bh_lieferanten_daten(jahr)
        liste = suche_filter(alle, suche, lambda e: f"{e['name']} {e['key']}")
        gewaehlt = self.query_text(query, "l") or (liste[0]["key"] if liste else "")
        e = next((x for x in alle if x["key"] == gewaehlt), None)
        zeilen = []
        for x in liste:
            if x["fehlt"]:
                stand = f'<span class="bh-status fehlt">{len(x["fehlt"])} Beleg(e) fehlen</span>'
            elif x["ohne_zahlung"]:
                stand = f'<span class="bh-status frage">{x["ohne_zahlung"]} Zahlung(en) offen</span>'
            else:
                stand = '<span class="bh-status da">✓ alles da</span>'
            zeilen.append(f"""<tr class="vw-klickzeile {'ist-aktiv' if e and x['key'] == e['key'] else ''}" data-href="/admin/buchhaltung/lieferanten?monat={monat}&l={quote_plus(x['key'])}{('&q=' + quote_plus(suche)) if suche else ''}">
                <td><b>{esc(x['name'])}</b></td><td class="zahl">{len(x['belege'])}</td><td class="zahl"><b>{esc(bh.betrag_text(x['summe']))}</b></td><td>{stand}</td></tr>""")
        detail = '<p class="vw-leer">Noch keine Lieferanten. Sie entstehen automatisch aus deinen Belegen und Zahlungen.</p>'
        if e:
            namen = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
            letzte6 = []
            m = monat
            for _ in range(6):
                letzte6.append(m)
                m = self.bh_vormonat(m)
            letzte6.reverse()
            hoechst = max([e["monate"].get(x, 0) for x in letzte6] + [1])
            balken = "".join(
                f'<div class="bh-balken-spalte"><span title="{esc(bh.betrag_text(e["monate"].get(x, 0)))}" style="height:{max(3, round(120 * e["monate"].get(x, 0) / hoechst))}px" class="{"jetzt" if x == monat else ""}"></span><small>{namen[int(x[5:]) - 1]}</small></div>'
                for x in letzte6)
            monate_mit = [v for k, v in e["monate"].items() if k]
            schnitt = round(sum(monate_mit) / len(monate_mit)) if monate_mit else 0
            belege_html = "".join(
                f'<button type="button" class="vw-zeile bh-zeile-knopf" data-bh-beleg="{b["id"]}"><span>{esc(bh.datum_de(b["datum"]))} · {esc(b["rechnungsnr"] or "ohne Nr.")}</span><b>{esc(bh.betrag_text(b["betrag"]))}</b></button>'
                for b in sorted(e["belege"], key=lambda b: b["datum"] or "", reverse=True)[:8])
            fehlt_html = "".join(
                f'<a class="vw-zeile" href="/admin/buchhaltung/bank?monat={(bu["datum"] or "")[:7]}&filter=offen"><span>{esc(bh.datum_de(bu["datum"]))} · Zahlung ohne Beleg</span><b class="minus">{esc(bh.betrag_text(bu["betrag"]))}</b></a>'
                for bu in e["fehlt"][:6])
            immer = ""
            if e["mail"]:
                immer = f"""<form method="post" action="/admin/buchhaltung/lieferant/immer" class="bh-immer"><input type="hidden" name="mail" value="{esc(e['mail'])}"><input type="hidden" name="zurueck" value="/admin/buchhaltung/lieferanten?monat={monat}&l={quote_plus(e['key'])}">
                    <label class="vw-schalter bh-schalter"><input type="checkbox" name="an" value="1" {'checked' if e['immer'] else ''} data-auto-submit><span>Alles von {esc(e['mail'])} ist eine Rechnung</span></label></form>"""
            detail = f"""
                <small class="bh-ueber">Lieferant</small>
                <h3 class="bh-detail-titel">{esc(e['name'])}</h3>
                <p class="vw-klein">{esc(e['mail']) + ' · Rechnungen kommen per Mail' if e['mail'] else 'Rechnungen kommen per Upload oder Foto'}</p>
                <h4 class="vw-zwischentitel">Ausgaben pro Monat</h4>
                <div class="bh-balken">{balken}</div>
                <div class="bh-mini-zahlen"><div><small>Ø pro Monat {esc(jahr)}</small><b>{esc(bh.betrag_text(schnitt))}</b></div><div><small>Summe {esc(jahr)}</small><b>{esc(bh.betrag_text(e['summe']))}</b></div></div>
                {f'<h4 class="vw-zwischentitel">Belege fehlen</h4><div class="vw-liste">{fehlt_html}</div>' if fehlt_html else ''}
                <h4 class="vw-zwischentitel">Letzte Belege</h4><div class="vw-liste">{belege_html or '<p class="vw-leer">Noch keine.</p>'}</div>
                {immer}"""
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.bh_kopf('lieferanten', f'Automatisch aus deinen Belegen und Zahlungen {esc(jahr)} – nichts einzutragen.', '', monat)}
        <div class="bh-zwei">
            <section class="bh-haupt">
                <form method="get" action="/admin/buchhaltung/lieferanten" class="vw-werkzeug"><input type="hidden" name="monat" value="{monat}">
                    <label class="vw-suche"><span class="sr-only">Suchen</span><input type="search" name="q" value="{esc(suche)}" placeholder="Lieferant suchen"></label></form>
                <div class="vw-tabelle-wrap"><table class="vw-tabelle">
                    <tr><th>Lieferant</th><th class="zahl">Belege {esc(jahr)}</th><th class="zahl">Summe {esc(jahr)}</th><th>Stand</th></tr>
                    {''.join(zeilen) or '<tr><td colspan="4" class="vw-leer">Noch keine Lieferanten.</td></tr>'}
                </table></div>
            </section>
            <aside class="vw-karte bh-seite bh-detail">{detail}</aside>
        </div>
        <dialog class="vw-dialog vw-seitenfenster bh-panel" id="bhBelegPanel"><div id="bhBelegPanelInhalt"></div></dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Lieferanten", body)

    def handle_bh_lieferant_immer(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        mail = self.form_value(form, "mail").strip().lower()
        zurueck = self.form_value(form, "zurueck")
        if not zurueck.startswith("/admin/buchhaltung/lieferanten"):
            zurueck = "/admin/buchhaltung/lieferanten"
        if mail:
            con = bh.db()
            if self.form_value(form, "an"):
                con.execute("INSERT OR REPLACE INTO gelernt (absender, titel, urteil, beispiel, erstellt) VALUES (?, '*', 'ja', 'von dir festgelegt', ?)", (mail, bh.jetzt_text()))
            else:
                con.execute("DELETE FROM gelernt WHERE absender=? AND titel='*' AND urteil='ja'", (mail,))
            con.commit()
            con.close()
        self.redirect(zurueck)

    # ---------------------------------------------------------- Export
    def show_bh_export(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        monat = self.bh_monat(query)
        z = bh.monats_zahlen(monat)
        con = bh.db()
        abschluss = con.execute("SELECT * FROM monate WHERE monat=?", (monat,)).fetchone()
        abschluesse = {r["monat"]: r for r in con.execute("SELECT * FROM monate")}
        unsicher = con.execute("SELECT COUNT(*) FROM belege WHERE status='unsicher'").fetchone()[0]
        er = con.execute("SELECT COUNT(*) FROM belege WHERE art IN ('ER','GS') AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND substr(datum,1,7)=?", (monat,)).fetchone()[0]
        ar = con.execute("SELECT COUNT(*) FROM belege WHERE art='AR' AND status NOT IN ('ignoriert','doppelt','portal','unsicher') AND substr(datum,1,7)=?", (monat,)).fetchone()[0]
        konten = con.execute("SELECT k.name, MAX(b.datum) bis FROM konten k LEFT JOIN buchungen b ON b.konto_id=k.id GROUP BY k.id").fetchall()
        nachtraege = con.execute("SELECT COUNT(*) FROM belege b JOIN monate m ON m.monat=substr(b.datum,1,7) WHERE b.erstellt > m.abgeschlossen_am AND b.status NOT IN ('ignoriert','doppelt','unsicher','portal')").fetchone()[0]
        con.close()
        ende = ((datetime.strptime(monat + "-01", "%Y-%m-%d") + timedelta(days=32)).replace(day=1) - timedelta(days=1)).date()
        auszug_ok = bool(konten) and all((k["bis"] or "") >= min(ende, bh.jetzt().date() - timedelta(days=1)).isoformat() for k in konten)

        def punkt(ok, titel, text):
            return f'<div class="bh-check"><span class="bh-check-zeichen {"ok" if ok else "warn"}">{"✓" if ok else "!"}</span><div><b>{esc(titel)}</b><small>{esc(text)}</small></div></div>'
        fehlend = z["offen"] + z["vorschlag"]
        checks = "".join([
            punkt(auszug_ok, "Kontoauszüge bis Monatsende", " · ".join(f"{k['name']} bis {bh.datum_de(k['bis'])}" for k in konten) or "Noch kein Kontoauszug hochgeladen"),
            punkt(not fehlend, f"{fehlend} Zahlung(en) ohne Beleg" if fehlend else "Alle Zahlungen haben einen Beleg",
                  "Du kannst trotzdem exportieren – sie stehen dann auf der Liste „Fehlende Belege“." if fehlend else f"{z['zugeordnet']} zugeordnet, {z['kein_beleg']} ohne Beleg nötig"),
            punkt(not unsicher, "Alle Dokumente geprüft" if not unsicher else f"{unsicher} „Rechnung?“-Frage(n) offen", "Keine offenen Fragen" if not unsicher else "Unter Belege oben beantworten"),
        ])
        inhalt = "".join(f'<div class="bh-ordner"><span>📁</span><span>{esc(n)}</span><small>{esc(c)}</small></div>' for n, c in [
            ("Rechnungseingang", f"{er} Belege"), ("Rechnungsausgang", f"{ar} Belege"), ("Fehlende_Belege.pdf", f"{fehlend} Zahlungen"),
            ("Offene_Rechnungen.pdf", "Rechnungen ohne Zahlung"), ("Abgleich.xlsx", "jede Zahlung mit ihrem Beleg")])
        andere = []
        for m in bh.monate_mit_daten()[:8]:
            if m == monat:
                continue
            ab = abschluesse.get(m)
            zz = bh.monats_zahlen(m)
            stand = (f'<span class="bh-status da">✓ abgeschlossen {esc(ab["abgeschlossen_am"][:10])}</span>' if ab
                     else (f'<span class="bh-status frage">{zz["offen"] + zz["vorschlag"]} fehlen</span>' if zz["offen"] + zz["vorschlag"] else '<span class="bh-status grau">offen</span>'))
            andere.append(f'<a class="vw-zeile" href="/admin/buchhaltung/export?monat={m}"><span>{m[5:]}/{m[:4]}</span>{stand}</a>')
        name = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"][int(monat[5:]) - 1]
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.bh_kopf('export', 'Ein Klick – du bekommst eine ZIP-Datei, die du bei DATEV hochlädst.', '', monat)}
        <div class="bh-zwei">
            <section class="vw-karte bh-haupt">
                <div class="vw-karte-kopf"><h3>{esc(name)} – bereit?</h3>{f'<span class="vw-marke gruen">abgeschlossen {esc(abschluss["abgeschlossen_am"][:10])}</span>' if abschluss else ''}</div>
                {checks}
                <div class="vw-knopfreihe bh-export-knoepfe">
                    <a class="button primary" href="/admin/buchhaltung/export.zip?monat={monat}">⤓ {esc(name)} als ZIP herunterladen</a>
                    <form method="post" action="/admin/buchhaltung/monat/{'oeffnen' if abschluss else 'abschliessen'}" {'' if abschluss else f'data-vw-confirm="{esc(name)} abschließen? Später gefundene Belege landen dann im Ordner Nachtrag."'}><input type="hidden" name="monat" value="{monat}"><button class="button" type="submit">{'Wieder öffnen' if abschluss else 'Monat abschließen'}</button></form>
                </div>
                <p class="vw-klein">Abschließen sperrt den Monat. Kommt danach noch ein Beleg, landet er beim nächsten Export im Ordner „Nachtrag“.</p>
            </section>
            <aside class="bh-seite">
                <section class="vw-karte"><div class="vw-karte-kopf"><h3>Inhalt der ZIP-Datei</h3></div>{inhalt}
                    <p class="vw-klein">Dateinamen: Datum_Art_Lieferant_Nummer_Betrag. E-Rechnungen zusätzlich als XML-Original.</p></section>
                <section class="vw-karte"><div class="vw-karte-kopf"><h3>Andere Monate</h3></div><div class="vw-liste">{''.join(andere) or '<p class="vw-leer">Noch keine.</p>'}</div>
                    {f'<p class="vw-klein">{nachtraege} Nachtrag/Nachträge für abgeschlossene Monate – sie kommen beim Export des jeweiligen Monats in den Ordner „Nachtrag“.</p>' if nachtraege else ''}</section>
            </aside>
        </div>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Export", body)

    # ---------------------------------------------------------- Einstellungen (Zahnrad)
    def show_bh_einstellungen(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        con = bh.db()
        quellen = con.execute("SELECT * FROM quellen ORDER BY name").fetchall()
        namen = bh.einstellung(con, "eigene_namen")
        domains = bh.einstellung(con, "eigene_domains")
        belege_adresse = bh.einstellung(con, "belege_adresse")
        erinnerung_an = bh.einstellung(con, "erinnerung_an")
        gelernt = con.execute("SELECT * FROM gelernt ORDER BY erstellt DESC").fetchall()
        regeln = con.execute("SELECT * FROM regeln ORDER BY name").fetchall()
        importe = con.execute("SELECT i.*, k.name konto FROM importe i LEFT JOIN konten k ON k.id=i.konto_id ORDER BY i.id DESC LIMIT 5").fetchall()
        con.close()
        karten, dialoge = [], []
        for q in quellen:
            d = dict(q)
            ist_portal = q["art"] in bh.PORTALE
            status = "Problem" if q["letzter_fehler"] else ("pausiert" if not q["aktiv"] else "aktiv")
            marke = "rot" if q["letzter_fehler"] else ("grau" if not q["aktiv"] else "gruen")
            karten.append(f"""
            <div class="bh-quelle-zeile" id="q-{q['id']}">
                <div><b>{esc(q['name'])}</b> <span class="vw-marke {marke}">{status}</span>
                    <small class="vw-klein-block">{('Kundennummer ' if ist_portal else '') + esc(q['benutzer'])} · {esc(q['letzter_status'] or 'noch nie abgeholt')}{' · jeder Anhang ist ein Beleg' if q['alles_ist_beleg'] and not ist_portal else ''}{(' · liest ab ' + esc(bh.datum_de(q['start_datum']))) if q['start_datum'] else ''}</small></div>
                <div class="vw-knopfreihe">
                    {self.bh_abholen_knopf(q['id'], 'Abholen', 'button')}
                    <a class="button" href="/admin/buchhaltung/protokoll?quelle={q['id']}">Protokoll</a>
                    <button type="button" class="button" data-dialog="quelle-{q['id']}">Bearbeiten</button>
                </div>
            </div>""")
            dialoge.append(f"""
            <dialog class="vw-dialog" id="quelle-{q['id']}">
                <div class="vw-dialog-kopf"><h3>{'Kundenportal bearbeiten' if ist_portal else 'Postfach bearbeiten'}</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
                <form method="post" action="/admin/buchhaltung/quelle/speichern" class="vw-formular">{self.bh_portal_formular(d) if ist_portal else self.bh_quelle_formular(d)}
                    <p class="vw-klein">Ändere „Ab wann einlesen“ auf ein früheres Datum, um ältere Mails noch einmal zu durchsuchen. Schon vorhandene Belege werden nicht doppelt angelegt.</p>
                    <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div></form>
                <div class="vw-knopfreihe">
                    <form method="post" action="/admin/buchhaltung/quelle/testen"><input type="hidden" name="quelle_id" value="{q['id']}"><button class="button" type="submit">Verbindung testen</button></form>
                    <form method="post" action="/admin/buchhaltung/quelle/neu-durchsuchen" data-vw-confirm="Postfach ab {esc(bh.datum_de(q['start_datum']) or 'den letzten 60 Tagen')} komplett neu durchsuchen? Schon vorhandene Belege werden nicht doppelt angelegt."><input type="hidden" name="quelle_id" value="{q['id']}"><button class="button" type="submit">Komplett neu durchsuchen</button></form>
                    <form method="post" action="/admin/buchhaltung/quelle/aktiv"><input type="hidden" name="quelle_id" value="{q['id']}"><button class="vw-leise" type="submit">{'Pausieren' if q['aktiv'] else 'Wieder aktivieren'}</button></form>
                </div>
                <form method="post" action="/admin/buchhaltung/quelle/loeschen" class="vw-gefahrzone" data-vw-confirm="Postfach „{esc(q['name'])}“ entfernen? Bereits gefundene Belege bleiben erhalten.">
                    <input type="hidden" name="quelle_id" value="{q['id']}"><span>Postfach entfernen (Belege bleiben)</span><button class="danger" type="submit">Entfernen</button></form>
            </dialog>""")
        gelernt_html = ('<div class="vw-tabelle-wrap vw-ohne-rand"><table class="vw-tabelle"><tr><th>Absender</th><th>Dokumentart</th><th>Entscheidung</th><th></th></tr>' + ''.join(
            f"""<tr><td>{esc(r['absender'] if r['absender'] != '*' else 'jeder Absender')}</td><td>{esc(r['titel'] if r['titel'] != '*' else 'alles')}<small class="vw-klein-block">{esc(r['beispiel'])}</small></td>
            <td>{'<span class="vw-marke gruen">Rechnung</span>' if r['urteil'] == 'ja' else '<span class="vw-marke grau">überspringen</span>'}</td>
            <td><form method="post" action="/admin/buchhaltung/erkennung/regel-loeschen"><input type="hidden" name="absender" value="{esc(r['absender'])}"><input type="hidden" name="titel" value="{esc(r['titel'])}"><button class="vw-leise" type="submit">Vergessen</button></form></td></tr>"""
            for r in gelernt) + '</table></div>') if gelernt else '<p class="vw-leer">Noch nichts gelernt.</p>'
        regeln_html = "".join(
            f'<li><span>{esc(r["muster"])}</span><form method="post" action="/admin/buchhaltung/regel/loeschen" class="vw-inline-form"><input type="hidden" name="regel_id" value="{r["id"]}"><button class="vw-leise" type="submit" aria-label="Regel löschen">×</button></form></li>'
            for r in regeln)
        importe_html = "".join(f'<li>{esc(i["erstellt"][:16])} · {esc(i["konto"] or "")} · {esc(i["dateiname"])}: {i["neu"]} neu, {i["doppelt"]} schon da</li>' for i in importe)
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {self.bh_lauf_html()}
        {admin_kopf('Buchhaltung · Einstellungen', 'Postfächer, Belegadresse, Regeln und gelernte Rechnungserkennung.', '<a class="button" href="/admin/buchhaltung">‹ Zurück zur Übersicht</a>')}
        <section class="vw-karte">
            <div class="vw-karte-kopf"><h3>Postfächer & Kundenportale</h3><div class="vw-knopfreihe"><button type="button" class="button" data-dialog="neuesPortal">+ Kundenportal</button><button type="button" class="primary" data-dialog="neueQuelle">+ Postfach verbinden</button></div></div>
            <p class="vw-klein">Die Postfächer werden nur gelesen – nichts wird gelöscht, verschoben oder als gelesen markiert. Passwörter werden verschlüsselt gespeichert. Abgeholt wird jede Nacht und morgens um halb sechs automatisch.</p>
            {''.join(karten) or '<p class="vw-leer">Noch kein Postfach. Tipp: Lege bei Strato ein eigenes Postfach belege@opapeters.de an und verbinde es hier mit „Jeder Anhang ist ein Beleg“.</p>'}
        </section>
        <section class="vw-karte" id="einstellungen">
            <div class="vw-karte-kopf"><h3>Allgemein</h3></div>
            <form method="post" action="/admin/buchhaltung/einstellungen" class="vw-formular">
                <div class="vw-zwei"><label>Deine Belegadresse<input type="email" name="belege_adresse" value="{esc(belege_adresse)}" placeholder="belege@opapeters.de"></label>
                    <p class="vw-klein">Monatserinnerung am 3. an <b>{esc(erinnerung_an or 'die Adresse des Zeiten-Exports')}</b> – Absender und Empfänger ändern Sie unter <a href="/admin/mailkonten">Mailkonten</a>.</p></div>
                <div class="vw-zwei"><label>Eigene Firmennamen (mit Komma)<input name="eigene_namen" value="{esc(namen)}"></label>
                    <label>Eigene E-Mail-Domains (mit Komma)<input name="eigene_domains" value="{esc(domains)}"></label></div>
                <p class="vw-klein">Rechnungen, in denen deine Firma als Verkäufer steht, gelten als Ausgangsrechnung.</p>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Speichern</button></div>
            </form>
        </section>
        <div class="vw-raster-2">
            <section class="vw-karte"><div class="vw-karte-kopf"><h3>Kein Beleg nötig</h3></div>
                <p class="vw-klein">Zahlungen, deren Empfänger oder Verwendungszweck diesen Text enthält, zählen nie als fehlend (z. B. Lohn, Finanzamt, Bankgebühren).</p>
                <ul class="bh-regeln">{regeln_html or '<li class="vw-klein">Noch keine Regeln.</li>'}</ul>
                <form method="post" action="/admin/buchhaltung/regel/neu" class="vw-inline-form"><input name="muster" placeholder="z. B. Finanzamt" required class="vw-wachsen"><button class="button" type="submit">+ Regel</button></form></section>
            <section class="vw-karte"><div class="vw-karte-kopf"><h3>Letzte Kontoauszüge</h3></div><ul class="bh-importe">{importe_html or '<li class="vw-klein">Noch nichts hochgeladen.</li>'}</ul></section>
        </div>
        <details class="vw-karte vw-aufklapp" id="gelernt">
            <summary>Rechnungserkennung: was das System gelernt hat ({len(gelernt)})</summary>
            <p class="vw-klein">Ein PDF wird nur übernommen, wenn es wie eine Rechnung aussieht. BWA, Umsatzberichte, Mahnungen, Angebote, Lieferscheine, AGB usw. werden übersprungen. Unklare Fälle landen unter Belege → „Ist das eine Rechnung?“.</p>
            {gelernt_html}
            <form method="post" action="/admin/buchhaltung/erkennung/neu-pruefen" class="vw-knopfreihe" data-vw-confirm="Alle noch nicht bestätigten Belege aus Postfächern neu prüfen? Nichts wird gelöscht.">
                <button class="button" type="submit">Alle Belege neu prüfen</button></form>
        </details>
        <form method="post" action="/admin/buchhaltung/leeren" class="vw-gefahrzone" data-vw-confirm="Wirklich ALLE Belege und Kontoauszüge löschen? Vorher wird automatisch eine Sicherung angelegt. Postfächer, Einstellungen und Gelerntes bleiben.">
            <span>Buchhaltung leeren – alle Belege und Kontoauszüge entfernen und bei null anfangen (mit Sicherung)</span><button class="danger" type="submit">Leeren</button></form>
        <dialog class="vw-dialog" id="neueQuelle">
            <div class="vw-dialog-kopf"><h3>Postfach verbinden</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/buchhaltung/quelle/speichern" class="vw-formular">{self.bh_quelle_formular()}
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Verbinden und testen</button></div></form>
        </dialog>
        <dialog class="vw-dialog" id="neuesPortal">
            <div class="vw-dialog-kopf"><h3>Kundenportal verbinden</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/buchhaltung/quelle/speichern" class="vw-formular">{self.bh_portal_formular()}
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Verbinden und Rechnungen holen</button></div></form>
        </dialog>
        {''.join(dialoge)}
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Buchhaltung · Einstellungen", body)

    def handle_bh_leeren(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        self.read_form()
        try:
            ziel = bh.alles_leeren("Von Hand geleert")
        except Exception as fehler:
            return self.redirect("/admin/buchhaltung/einstellungen?error=" + quote_plus(f"Leeren fehlgeschlagen: {fehler}"))
        self.redirect("/admin/buchhaltung?msg=" + quote_plus(f"Alles geleert. Sicherung: {os.path.basename(ziel)}. Ab jetzt kommen nur neue Mails dazu."))

    def handle_bh_sammel(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        monat = self.form_value(form, "monat").strip()
        filt = self.form_value(form, "filter").strip()
        zurueck = self.bh_zurueck_bank(monat)
        ids = [int(k[2:]) for k, v in form.items() if k.startswith("b_") and k[2:].isdigit() and v]
        if not ids:
            return self.redirect(zurueck + "error=" + quote_plus("Bitte zuerst Zahlungen ankreuzen."))
        aktion = self.form_value(form, "aktion")
        con = bh.db()
        zeilen = con.execute(f"SELECT * FROM buchungen WHERE id IN ({','.join('?' for _ in ids)}) AND status != 'zugeordnet'", ids).fetchall()
        vorhandene = {bh.schluessel_text(r["muster"]) for r in con.execute("SELECT muster FROM regeln")}
        con.close()
        if aktion == "offen":
            con = bh.db()
            regel_ids = {r["regel_id"] for r in zeilen if r["regel_id"]}
            regel_namen = [r["muster"] for r in con.execute(f"SELECT muster FROM regeln WHERE id IN ({','.join('?' for _ in regel_ids)})", list(regel_ids))] if regel_ids else []
            con.executemany("UPDATE buchungen SET status='offen', regel_id=NULL, notiz='' WHERE id=?", [(r["id"],) for r in zeilen])
            bh.protokolliere(con, "zuordnung", f"{len(zeilen)} Buchungen wieder als fehlend markiert")
            con.commit()
            con.close()
            for rid in regel_ids:  # sonst würde die Regel sie sofort wieder abhaken
                bh.regel_loeschen(rid)
            bh.abgleichen()
            text = f"{len(zeilen)} Zahlung(en) wieder als fehlend markiert."
            if regel_namen:
                text += f" Regel(n) entfernt: {', '.join(regel_namen[:5])}."
            return self.redirect(zurueck + "msg=" + quote_plus(text))
        immer = bool(self.form_value(form, "immer"))
        neue_regeln = []
        for r in zeilen:
            muster = ""
            name = (r["gegenpartei"] or "").strip()[:60]
            if immer and name and bh.schluessel_text(name) not in vorhandene:
                muster = name
                vorhandene.add(bh.schluessel_text(name))
                neue_regeln.append(name)
            bh.kein_beleg(r["id"], muster)
        text = f"{len(zeilen)} Zahlung(en) als „kein Beleg nötig“ markiert."
        if neue_regeln:
            text += f" Regeln angelegt für: {', '.join(neue_regeln[:5])}{' …' if len(neue_regeln) > 5 else ''}."
        self.redirect(zurueck + "msg=" + quote_plus(text))

    def show_bh_vorschau(self, query=None):
        if not self.is_admin():
            return self.send_html(b"", 403)
        bid = self.query_text(query or {}, "id")
        daten = bh.vorschau(int(bid)) if bid.isdigit() else None
        if not daten:
            ersatz = ('<svg xmlns="http://www.w3.org/2000/svg" width="360" height="240" viewBox="0 0 360 240"><rect width="360" height="240" fill="#F4F1EC"/>'
                      '<text x="180" y="128" text-anchor="middle" font-family="Arial,sans-serif" font-size="18" fill="#6B5D52">Keine Vorschau</text></svg>').encode()
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(ersatz)))
            self.send_header("Cache-Control", "private, max-age=600")
            self.end_headers()
            self.wfile.write(ersatz)
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(daten)))
        self.send_header("Cache-Control", "private, max-age=86400")
        self.end_headers()
        self.wfile.write(daten)

    def bh_uebersprungen_html(self, eintraege):
        if not eintraege:
            return ""
        zeilen = "".join(
            f"""<div class="bh-punkt"><div class="bh-punkt-text"><b>{esc(e['dateiname'] or 'Dokument')}</b> · {esc(parseaddr(e['absender'] or '')[1] or e['quelle'] or '')}
                <small>{esc((e['mail_datum'] or e['erstellt'] or '')[:10])} · {esc(e['betreff'] or '')[:70]} · {esc(e['grund'])}</small></div>
                <a class="button" href="/admin/buchhaltung/uebersprungen/datei?id={e['id']}" target="_blank" rel="noopener">Ansehen</a>
                <form method="post" action="/admin/buchhaltung/uebersprungen/uebernehmen" class="vw-inline-form"><input type="hidden" name="id" value="{e['id']}"><button class="button" type="submit">Doch übernehmen</button></form></div>"""
            for e in eintraege)
        return f"""<section class="vw-karte"><div class="vw-karte-kopf"><h3>Beim Abholen übersprungen ({len(eintraege)})</h3></div>
            <p class="vw-klein">Diese Anhänge hat das System als „keine Rechnung“ erkannt (z. B. BWA, AGB, Mahnung). Sie werden 90 Tage aufgehoben. Falsch aussortiert? „Doch übernehmen“ – dann merkt sich das System den Absender.</p>{zeilen}</section>"""

    def show_bh_uebersprungen_datei(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        eid = self.query_text(query or {}, "id")
        con = bh.db()
        e = con.execute("SELECT * FROM uebersprungen WHERE id=?", (eid,)).fetchone() if eid.isdigit() else None
        con.close()
        pfad = bh.uebersprungen_pfad(e) if e else ""
        if not pfad:
            return self.send_html("<p>Datei nicht mehr vorhanden.</p>".encode("utf-8"), 404)
        typ = {".pdf": "application/pdf", ".xml": "application/xml", ".png": "image/png"}.get(os.path.splitext(pfad)[1].lower(), "application/octet-stream")
        with open(pfad, "rb") as f:
            self.send_bytes(f.read(), typ, e["dateiname"] or os.path.basename(pfad))

    def handle_bh_uebersprungen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        eid = self.form_value(form, "id")
        if not eid.isdigit():
            return self.redirect("/admin/buchhaltung/belege?filter=ignoriert")
        beleg_id, text = bh.uebersprungen_uebernehmen(int(eid))
        self.redirect("/admin/buchhaltung/belege?filter=ignoriert&" + ("msg=" if beleg_id else "error=") + quote_plus(text))

    def handle_bh_urteil_sammel(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        urteil = self.form_value(form, "urteil")
        ids = [int(k[2:]) for k, v in form.items() if k.startswith("b_") and v and k[2:].isdigit()]
        if urteil not in ("ja", "nein") or not ids:
            return self.redirect("/admin/buchhaltung/belege#rechnung-frage")
        for bid in ids:
            bh.beleg_aendern(bid, {"status": "neu" if urteil == "ja" else "ignoriert", "notiz": "" if urteil == "ja" else "Keine Rechnung (von dir aussortiert)"})
            try:
                bh.lernen(bid, urteil)
            except Exception:
                pass
        bh.abgleichen()
        text = f"{len(ids)} Dokument(e) als Rechnung übernommen." if urteil == "ja" else f"{len(ids)} Dokument(e) aussortiert."
        self.redirect("/admin/buchhaltung/belege?msg=" + quote_plus(text + " Gemerkt für ähnliche Dokumente."))

    def handle_bh_neu_durchsuchen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        qid = self.form_value(form, "quelle_id")
        if qid.isdigit():
            bh.quelle_neu_durchsuchen(int(qid))
            sofort = bh.alle_abholen(int(qid))
            text = ("Das Postfach wird jetzt ab dem Startdatum komplett neu durchsucht." if sofort else
                    "Ein anderes Postfach wird gerade gelesen – dieses ist eingereiht und kommt direkt danach dran.")
            return self.redirect("/admin/buchhaltung/einstellungen?msg=" + quote_plus(text + " Doppelte Belege entstehen dabei nicht."))
        self.redirect("/admin/buchhaltung/einstellungen")

    def show_bh_protokoll(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        qid = self.query_text(query, "quelle")
        filt = self.query_text(query, "filter") or "alle"
        suche = self.query_text(query, "q")
        con = bh.db()
        quellen = con.execute("SELECT id, name FROM quellen ORDER BY name").fetchall()
        if not qid.isdigit() and quellen:
            qid = str(quellen[0]["id"])
        quelle = next((q for q in quellen if str(q["id"]) == qid), None)
        zeilen = con.execute("SELECT * FROM abhol_protokoll WHERE quelle_id=? ORDER BY id DESC LIMIT 1500", (int(qid) if qid.isdigit() else -1,)).fetchall()
        con.close()
        zahl = {}
        for z in zeilen:
            zahl[z["art"]] = zahl.get(z["art"], 0) + 1
        gruppen = {"alle": None, "beleg": ("beleg",), "pruefen": ("unsicher", "portal"), "keine": ("keine", "doppelt", "vorhanden", "kasse"), "ohne": ("ohne",), "fehler": ("fehler",)}
        if gruppen.get(filt):
            zeilen = [z for z in zeilen if z["art"] in gruppen[filt]]
        if suche:
            zeilen = suche_filter(zeilen, suche, lambda z: f"{z['von']} {z['betreff']} {z['ergebnis']}")
        chips = [("alle", "Alle"), ("beleg", f"Neue Belege {zahl.get('beleg', 0)}"), ("pruefen", f"Zum Prüfen {zahl.get('unsicher', 0) + zahl.get('portal', 0)}"),
                 ("keine", f"Keine Rechnung / schon da {sum(zahl.get(a, 0) for a in ('keine', 'doppelt', 'vorhanden', 'kasse'))}"), ("ohne", f"Ohne Anhang {zahl.get('ohne', 0)}"), ("fehler", f"Fehler {zahl.get('fehler', 0)}")]
        chips_html = "".join(f'<a class="vw-chip" aria-pressed="{"true" if k == filt else "false"}" href="/admin/buchhaltung/protokoll?quelle={qid}&filter={k}">{esc(t)}</a>' for k, t in chips)
        farbe = {"beleg": "da", "unsicher": "frage", "portal": "frage", "fehler": "fehlt", "keine": "grau", "ohne": "grau", "vorhanden": "grau", "doppelt": "grau", "kasse": "grau"}
        text = {"beleg": "Beleg", "unsicher": "Rechnung?", "portal": "Portal", "fehler": "Fehler", "keine": "keine Rechnung", "ohne": "ohne Anhang", "vorhanden": "schon da", "doppelt": "doppelt", "kasse": "Kasse"}
        tabelle = "".join(
            f"""<tr><td>{esc((z['mail_datum'] or '')[:16])}<small class="vw-klein-block">{esc(z['ordner'])}</small></td>
                <td><b>{esc(parseaddr(z['von'] or '')[0] or parseaddr(z['von'] or '')[1])}</b><small class="vw-klein-block">{esc(z['betreff'])}</small></td>
                <td><span class="bh-status {farbe.get(z['art'], 'grau')}">{esc(text.get(z['art'], z['art']))}</span><small class="vw-klein-block">{esc(z['ergebnis'])}</small></td></tr>"""
            for z in zeilen[:800])
        auswahl = "".join(f'<a class="vw-chip" aria-pressed="{"true" if str(q["id"]) == qid else "false"}" href="/admin/buchhaltung/protokoll?quelle={q["id"]}">{esc(q["name"])}</a>' for q in quellen) if len(quellen) > 1 else ""
        body = f"""
        {admin_kopf('Abhol-Protokoll' + (' · ' + esc(quelle['name']) if quelle else ''), 'Jede gelesene Mail mit Ergebnis – so siehst du genau, warum eine Rechnung (nicht) übernommen wurde.', '<a class="button" href="/admin/buchhaltung/einstellungen">‹ Zurück</a>')}
        {f'<div class="vw-chips">{auswahl}</div>' if auswahl else ''}
        <form method="get" action="/admin/buchhaltung/protokoll" class="vw-werkzeug bh-filterleiste"><input type="hidden" name="quelle" value="{esc(qid)}"><input type="hidden" name="filter" value="{esc(filt)}">
            <div class="vw-chips">{chips_html}</div>
            <label class="vw-suche"><span class="sr-only">Suchen</span><input type="search" name="q" value="{esc(suche)}" placeholder="Absender oder Betreff"></label></form>
        <div class="vw-tabelle-wrap"><table class="vw-tabelle">
            <tr><th>Mail vom</th><th>Absender · Betreff</th><th>Ergebnis</th></tr>
            {tabelle or '<tr><td colspan="3" class="vw-leer">Noch nichts protokolliert. Nach dem nächsten Abholen steht hier jede gelesene Mail.</td></tr>'}
        </table></div>
        <p class="vw-klein">„Keine Rechnung“-Anhänge findest du unter Belege → Aussortiert und kannst sie dort doch übernehmen.</p>"""
        self.admin_seite("Abhol-Protokoll", body)


    # ------------------------------------------------------------------ Inventur
    def inventur_zaehl_html(self, inventur, location, admin=False):
        """Zählliste eines Standorts – gleiche Ansicht für Mitarbeiter und Admin (Korrektur)."""
        lid = location["id"]
        produkte = inventur_produkte(lid)
        posten = inventur_posten(inventur["id"], lid)
        mengen = {p["product_id"]: p for p in posten if p["product_id"] is not None}
        freie = [p for p in posten if p["product_id"] is None]
        gezaehlt = sum(1 for p in produkte if p["id"] in mengen)
        gruppen = {}
        for p in produkte:
            gruppen.setdefault((product_categories(p) or ["Allgemein"])[0], []).append(p)
        bloecke = []
        for gruppe in sorted(gruppen, key=str.lower):
            zeilen = []
            for p in gruppen[gruppe]:
                eintrag = mengen.get(p["id"])
                # AP09: ganze Gebinde und (wenn der Inhalt bekannt ist) lose Menge getrennt eintragen
                ganz_wert = (eintrag["gebinde_ganz"] if eintrag and eintrag["gebinde_ganz"] is not None else (eintrag["menge"] if eintrag else None))
                wert = inventur_menge_text(ganz_wert) if eintrag else ""
                inhalt_menge = p["inhalt_menge"] if "inhalt_menge" in p.keys() else None
                inhalt_einheit = (p["inhalt_einheit"] if "inhalt_einheit" in p.keys() else "") or ""
                lose_feld = ""
                if inhalt_menge and float(inhalt_menge) > 0 and inhalt_einheit:
                    lose_wert = inventur_menge_text(eintrag["lose_menge"]) if eintrag and eintrag["lose_menge"] else ""
                    lose_feld = (f'<label class="inv-lose">+ lose <input type="text" inputmode="decimal" autocomplete="off" class="inv-feld inv-lose-feld" data-inv-lose '
                                 f'value="{esc(lose_wert)}" placeholder="0" aria-label="Lose Menge {esc(p["name"])} in {esc(inhalt_einheit)}"><span>{esc(inhalt_einheit)}</span></label>')
                zeilen.append(f"""
                <div class="inv-zeile{' ist-gezaehlt' if eintrag else ''}" data-inv-zeile data-suche="{esc(' '.join([p['name'] or '', p['package_size'] or '', gruppe, p['source'] or '']))}">
                    <div class="inv-name"><b>{esc(p['name'])}</b><small>Gebinde: {esc(p['package_size'] or 'ohne Angabe')}</small></div>
                    <div class="inv-eingabe">
                        <button type="button" class="inv-knopf" data-inv-minus aria-label="Eins weniger">−</button>
                        <input type="text" inputmode="decimal" autocomplete="off" class="inv-feld" data-inv-produkt="{p['id']}" value="{esc(wert)}" placeholder="–" aria-label="Gebinde {esc(p['name'])}">
                        <button type="button" class="inv-knopf" data-inv-plus aria-label="Eins mehr">+</button>
                        {lose_feld}
                        <span class="inv-status" aria-live="polite"></span>
                    </div>
                </div>""")
            fertig_in_gruppe = sum(1 for p in gruppen[gruppe] if p["id"] in mengen)
            bloecke.append(f"""
            <details class="inv-gruppe" open>
                <summary><span>{esc(gruppe)}</span><small data-inv-gruppenzahl>{fertig_in_gruppe} / {len(gruppen[gruppe])}</small></summary>
                {''.join(zeilen)}
            </details>""")
        ziel = "/admin/inventur/zaehlen" if admin else "/inventur"
        verstecke = f'<input type="hidden" name="inventur_id" value="{inventur["id"]}"><input type="hidden" name="location_id" value="{esc(lid)}">'
        freie_html = "".join(f"""
            <div class="inv-zeile ist-gezaehlt">
                <div class="inv-name"><b>{esc(f['name'])}</b><small>{esc(f['gebinde'])}{(' · ' + esc(f['gezaehlt_von'])) if f['gezaehlt_von'] else ''}</small></div>
                <div class="inv-eingabe"><span class="inv-frei-menge">{esc(inventur_menge_text(f['menge']))}</span>
                    <form method="post" action="/inventur/frei-loeschen" class="inv-inline">{verstecke}<input type="hidden" name="posten_id" value="{f['id']}"><input type="hidden" name="zurueck" value="{ziel}"><button type="submit" class="inv-knopf" aria-label="Entfernen">×</button></form>
                </div>
            </div>""" for f in freie)
        namen = get_time_employee_names(True)
        namen_optionen = '<option value="">Name wählen</option>' + "".join(f'<option value="{esc(n)}">{esc(n)}</option>' for n in namen)
        stichtag = datetime.strptime(inventur["stichtag"], "%Y-%m-%d").strftime("%d.%m.%Y")
        hinweis = f'<p class="inv-hinweis">{esc(inventur["notiz"])}</p>' if inventur["notiz"] else ""
        return f"""
        <section class="box inv-kopf">
            <div class="section-head"><div>
                <h2>{esc(inventur['titel'])}</h2>
                <p class="muted">{esc(location['name'])} · Stichtag {stichtag}</p>
            </div><span class="pill" data-inv-fortschritt>{gezaehlt} / {len(produkte)}</span></div>
            <div class="inv-balken"><span data-inv-balken style="width:{(100 * gezaehlt // len(produkte)) if produkte else 0}%"></span></div>
            {hinweis}
            <div class="inv-wer">
                <label>Wer zählt?{f'<select data-inv-von>{namen_optionen}</select>' if namen else '<input data-inv-von placeholder="Dein Name">'}</label>
                <label>Artikel suchen<input type="search" data-inv-suche placeholder="z. B. Waffel"></label>
            </div>
            <div class="inv-filter">
                <label>Warengruppe<select data-inv-gruppenwahl><option value="">Alle Gruppen</option>{"".join(f'<option value="{esc(g)}">{esc(g)}</option>' for g in sorted(gruppen, key=str.lower))}</select></label>
                <label class="vw-schalter"><input type="checkbox" data-inv-nur-offen><span>Nur noch nicht gezählte</span></label>
            </div>
            <p class="muted inv-erklaerung">Zähle in <b>Gebinden</b> (z. B. Karton, Eimer, Sack – steht unter dem Namen). Ist ein Gebinde angebrochen, trage die <b>losen</b> Einheiten (z. B. Liter) im Feld daneben ein. Leer lassen = noch nicht gezählt, <b>0</b> = nichts mehr da. Jede Eingabe wird sofort gespeichert und bleibt erhalten, wenn du später weiterzählst.</p>
        </section>
        <div class="inv-liste" data-inv-liste data-inventur="{inventur['id']}" data-standort="{esc(lid)}" data-ziel="{'/admin/inventur/menge' if admin else '/inventur/menge'}">
            {''.join(bloecke) or '<p class="muted box">Für diesen Standort ist kein Sortiment hinterlegt. Unten kannst du Artikel frei eintragen.</p>'}
        </div>
        <section class="box">
            <h2>Weitere Artikel</h2>
            <p class="muted">Etwas gefunden, das nicht in der Liste steht? Hier frei eintragen.</p>
            <div class="inv-liste">{freie_html}</div>
            <form method="post" action="/inventur/frei" class="inv-frei-form" data-inv-frei>{verstecke}<input type="hidden" name="zurueck" value="{ziel}"><input type="hidden" name="von" value="">
                <label>Artikel *<input name="name" required maxlength="120" placeholder="z. B. Schokostreusel"></label>
                <label>Gebinde<input name="gebinde" maxlength="60" placeholder="z. B. 1 kg Beutel"></label>
                <label>Menge *<input name="menge" required inputmode="decimal" placeholder="z. B. 3"></label>
                <button class="button" type="submit">+ Hinzufügen</button>
            </form>
        </section>
        {'' if admin else f'''<section class="box inv-fertig">
            <form method="post" action="/inventur/fertig" data-inv-fertig>{verstecke}<input type="hidden" name="von" value="">
                <p class="muted">Alles gezählt? Dann hier fertig melden. Du kannst danach trotzdem noch Mengen ändern, solange die Inventur offen ist.</p>
                <button class="primary" type="submit">Inventur für {esc(location['name'])} fertig melden</button>
            </form>
        </section>'''}
        <script>
        (function () {{
          var liste = document.querySelector('[data-inv-liste]');
          if (!liste) return;
          var ziel = liste.getAttribute('data-ziel');
          var vonFeld = document.querySelector('[data-inv-von]');
          try {{ var gemerkt = localStorage.getItem('invVon'); if (gemerkt && vonFeld) vonFeld.value = gemerkt; }} catch (e) {{}}
          if (vonFeld) vonFeld.addEventListener('change', function () {{ try {{ localStorage.setItem('invVon', vonFeld.value); }} catch (e) {{}} }});
          function von() {{ return vonFeld ? vonFeld.value : ''; }}
          function zahl(t) {{ t = (t || '').trim().replace(/\\s/g, ''); if (!t) return null; if (t.indexOf(',') >= 0) t = t.replace(/\\./g, '').replace(',', '.'); var z = parseFloat(t); return isNaN(z) ? NaN : z; }}
          function text(z) {{ return (Math.round(z * 1000) / 1000).toString().replace('.', ','); }}
          function zaehlen() {{
            var alle = liste.querySelectorAll('[data-inv-zeile]'), n = 0;
            alle.forEach(function (z) {{ if (z.classList.contains('ist-gezaehlt')) n++; }});
            var f = document.querySelector('[data-inv-fortschritt]'); if (f) f.textContent = n + ' / ' + alle.length;
            var bal = document.querySelector('[data-inv-balken]'); if (bal) bal.style.width = (alle.length ? Math.floor(100 * n / alle.length) : 0) + '%';
            filtern();
            liste.querySelectorAll('.inv-gruppe').forEach(function (g) {{
              var zz = g.querySelectorAll('[data-inv-zeile]'), m = 0; zz.forEach(function (z) {{ if (z.classList.contains('ist-gezaehlt')) m++; }});
              var s = g.querySelector('[data-inv-gruppenzahl]'); if (s) s.textContent = m + ' / ' + zz.length;
            }});
          }}
          function filtern() {{
            var nurOffen = document.querySelector('[data-inv-nur-offen]'), wahl = document.querySelector('[data-inv-gruppenwahl]');
            var offen = nurOffen && nurOffen.checked, gruppe = wahl ? wahl.value : '';
            liste.querySelectorAll('.inv-gruppe').forEach(function (g) {{
              var name = g.querySelector('summary span').textContent, sichtbar = 0;
              g.querySelectorAll('[data-inv-zeile]').forEach(function (z) {{
                var weg = (offen && z.classList.contains('ist-gezaehlt')) || (gruppe && name !== gruppe);
                z.classList.toggle('inv-weg', !!weg); if (!weg) sichtbar++;
              }});
              g.classList.toggle('inv-weg', !sichtbar);
            }});
          }}
          ['[data-inv-nur-offen]', '[data-inv-gruppenwahl]'].forEach(function (w) {{ var x = document.querySelector(w); if (x) x.addEventListener('change', filtern); }});
          function speichern(feld, versuch) {{
            var zeile = feld.closest('[data-inv-zeile]'), status = zeile.querySelector('.inv-status');
            var wert = zahl(feld.value);
            if (wert !== null && (isNaN(wert) || wert < 0)) {{ status.textContent = '!'; status.className = 'inv-status fehler'; status.title = 'Bitte eine Zahl eingeben'; return; }}
            status.textContent = '…'; status.className = 'inv-status';
            var loseFeld = zeile.querySelector('[data-inv-lose]');
            var daten = new URLSearchParams({{ inventur_id: liste.getAttribute('data-inventur'), location_id: liste.getAttribute('data-standort'), product_id: feld.getAttribute('data-inv-produkt'), menge: feld.value, lose: loseFeld ? loseFeld.value : '', von: von() }});
            fetch(ziel, {{ method: 'POST', body: daten, headers: {{ 'Content-Type': 'application/x-www-form-urlencoded' }}, credentials: 'same-origin' }})
              .then(function (r) {{ return r.json(); }})
              .then(function (j) {{
                if (!j.ok) throw new Error(j.fehler || 'Fehler');
                status.textContent = '✓'; status.className = 'inv-status ok'; status.title = 'gespeichert';
                zeile.classList.toggle('ist-gezaehlt', wert !== null); zaehlen();
              }})
              .catch(function (e) {{
                status.textContent = '!'; status.className = 'inv-status fehler'; status.title = 'Nicht gespeichert: ' + e.message;
                if (!versuch) setTimeout(function () {{ speichern(feld, 1); }}, 4000);
              }});
          }}
          liste.addEventListener('change', function (e) {{
            if (e.target.matches('[data-inv-produkt]')) speichern(e.target);
            else if (e.target.matches('[data-inv-lose]')) {{ var z = e.target.closest('[data-inv-zeile]'); var g = z.querySelector('[data-inv-produkt]'); if (g.value.trim() === '' && e.target.value.trim() !== '') g.value = '0'; speichern(g); }}
          }});
          liste.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' && e.target.matches('[data-inv-produkt]')) {{ e.preventDefault(); e.target.blur(); }} }});
          liste.addEventListener('click', function (e) {{
            var k = e.target.closest('[data-inv-plus],[data-inv-minus]'); if (!k) return;
            var feld = k.parentNode.querySelector('[data-inv-produkt]'), z = zahl(feld.value);
            if (z === null || isNaN(z)) z = 0;
            z = k.hasAttribute('data-inv-plus') ? z + 1 : Math.max(0, z - 1);
            feld.value = text(z); speichern(feld);
          }});
          var suche = document.querySelector('[data-inv-suche]');
          document.addEventListener('DOMContentLoaded', function () {{
            if (!suche || !window.opSuche) return;
            window.opSuche.verbinden({{
              feld: suche,
              zeilen: function () {{ return liste.querySelectorAll('[data-inv-zeile]'); }},
              gruppen: function () {{ return liste.querySelectorAll('.inv-gruppe'); }},
              zeilenWahl: '[data-inv-zeile]:not([hidden])',
              titelWahl: '.inv-name b',
              unterWahl: '.inv-name small',
              beiAuswahl: function (zeile) {{
                // direkt ins Mengenfeld springen – darum geht es beim Zaehlen
                var gruppe = zeile.closest('.inv-gruppe');
                if (gruppe) gruppe.open = true;
                if (zeile.scrollIntoView) zeile.scrollIntoView({{ block: 'center' }});
                var feldchen = zeile.querySelector('[data-inv-produkt]');
                if (feldchen) {{ feldchen.focus(); feldchen.select(); }}
                zeile.classList.add('op-gefunden');
                setTimeout(function () {{ zeile.classList.remove('op-gefunden'); }}, 1600);
              }}
            }});
          }});
          document.querySelectorAll('[data-inv-frei],[data-inv-fertig]').forEach(function (f) {{
            f.addEventListener('submit', function (e) {{
              var v = von(); f.querySelector('[name=von]').value = v;
              if (f.hasAttribute('data-inv-fertig')) {{
                if (!v) {{ e.preventDefault(); alert('Bitte oben eintragen, wer gezählt hat.'); if (vonFeld) vonFeld.focus(); return; }}
                var offen = liste.querySelectorAll('[data-inv-zeile]:not(.ist-gezaehlt)').length;
                if (offen && !confirm(offen + ' Artikel sind noch nicht gezählt. Trotzdem fertig melden?')) e.preventDefault();
              }}
            }});
          }});
        }})();
        </script>"""

    def show_inventur(self, query=None):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location:
            return self.redirect("/login")
        query = query or {}
        msg = (query.get("msg", [""])[0] or "").strip()
        inventur = inventur_offen_fuer(buyer_key)
        if not inventur:
            body = '<section class="box narrow"><h2>Inventur</h2><p class="muted">Gerade läuft keine Inventur für diesen Standort.</p><a class="button" href="/cockpit">Zurück</a></section>'
            return self.send_html(page("Inventur", body, buyer_key=buyer_key))
        body = (f'<div class="success box narrow">{esc(msg)}</div>' if msg else "") + self.inventur_zaehl_html(inventur, location)
        self.send_html(page("Inventur", body, buyer_key=buyer_key))

    def inventur_recht(self, form):
        """-> (inventur, location_id, ist_admin) wenn der Aufrufer hier zählen darf, sonst None"""
        iid = self.form_value(form, "inventur_id").strip()
        lid = self.form_value(form, "location_id").strip()
        if not iid.isdigit():
            return None
        inventur = inventur_holen(int(iid))
        if not inventur or lid not in inventur_standort_ids(inventur):
            return None
        if self.is_admin():
            return inventur, lid, True
        if self.current_buyer_key() == lid and inventur["status"] == "offen":
            return inventur, lid, False
        return None

    def handle_inventur_menge(self):
        form = self.read_form()
        recht = self.inventur_recht(form)
        if not recht:
            return self.send_json({"ok": False, "fehler": "Keine Berechtigung oder Inventur abgeschlossen"}, 403)
        inventur, lid, _ = recht
        if invm.ist_festgeschrieben(inventur):
            return self.send_json({"ok": False, "fehler": "Die Inventur ist abgeschlossen und festgeschrieben."}, 409)
        pid = self.form_value(form, "product_id").strip()
        roh = self.form_value(form, "menge")
        menge = inventur_zahl(roh)
        if roh.strip() and menge is None:
            return self.send_json({"ok": False, "fehler": "Bitte eine Zahl eingeben"}, 400)
        if menge is not None and menge < 0:
            return self.send_json({"ok": False, "fehler": "Bitte keine negative Menge eingeben"}, 400)
        lose_roh = self.form_value(form, "lose")
        lose = inventur_zahl(lose_roh)
        if lose_roh.strip() and (lose is None or lose < 0):
            return self.send_json({"ok": False, "fehler": "Lose Menge bitte als Zahl eingeben"}, 400)
        ganz = menge
        if pid.isdigit() and menge is not None and lose:
            con = db()
            produkt = con.execute("SELECT inhalt_menge FROM products WHERE id=? AND unternehmen_id=?", (int(pid), unternehmen_jetzt())).fetchone()
            con.close()
            try:
                menge = invm.menge_aus(ganz, lose, produkt["inhalt_menge"] if produkt else None)
            except invm.InvFehler as fehler:
                return self.send_json({"ok": False, "fehler": str(fehler)}, 400)
        elif menge is None and lose:
            return self.send_json({"ok": False, "fehler": "Bitte zuerst die ganzen Gebinde eintragen (auch 0)."}, 400)
        if not pid.isdigit() or not inventur_menge_speichern(inventur["id"], lid, int(pid), menge, self.form_value(form, "von"),
                                                              ganz=ganz, lose=lose if lose else None):
            return self.send_json({"ok": False, "fehler": "Artikel nicht gefunden oder Inventur festgeschrieben"}, 400)
        return self.send_json({"ok": True, "menge": menge})

    def handle_inventur_frei(self, loeschen=False):
        form = self.read_form()
        recht = self.inventur_recht(form)
        zurueck = self.form_value(form, "zurueck")
        if not recht:
            return self.redirect("/inventur" if zurueck != "/admin/inventur/zaehlen" else "/admin/inventur")
        inventur, lid, ist_admin = recht
        ziel = f"/admin/inventur/zaehlen?id={inventur['id']}&standort={quote_plus(lid)}" if ist_admin and zurueck == "/admin/inventur/zaehlen" else "/inventur"
        if invm.ist_festgeschrieben(inventur):
            return self.redirect(ziel + ("&" if "?" in ziel else "?") + "msg=" + quote_plus("Die Inventur ist abgeschlossen und festgeschrieben."))
        con = db()
        if loeschen:
            pid = self.form_value(form, "posten_id").strip()
            if pid.isdigit():
                con.execute("DELETE FROM inventur_posten WHERE id=? AND inventur_id=? AND location_id=? AND product_id IS NULL AND unternehmen_id=?",
                            (int(pid), inventur["id"], lid, unternehmen_jetzt()))
        else:
            name = self.form_value(form, "name").strip()[:120]
            menge = inventur_zahl(self.form_value(form, "menge"))
            if not name or menge is None:
                con.close()
                trenner = "&" if "?" in ziel else "?"
                return self.redirect(ziel + trenner + "msg=" + quote_plus("Bitte Artikel und Menge (Zahl) eintragen."))
            con.execute("INSERT INTO inventur_posten (inventur_id, location_id, product_id, name, gebinde, kategorie, menge, einkaufspreis, gezaehlt_von, geaendert, unternehmen_id) "
                        "VALUES (?, ?, NULL, ?, ?, 'Weitere Artikel', ?, NULL, ?, ?, ?)",
                        (inventur["id"], lid, name, self.form_value(form, "gebinde").strip()[:60], menge, self.form_value(form, "von").strip()[:60], inventur_jetzt(), unternehmen_jetzt()))
        con.commit()
        con.close()
        self.redirect(ziel + "#weitere")

    def handle_inventur_fertig(self):
        form = self.read_form()
        recht = self.inventur_recht(form)
        if not recht:
            return self.redirect("/inventur")
        inventur, lid, _ = recht
        von = self.form_value(form, "von").strip()[:60]
        con = db()
        if invm.ist_festgeschrieben(inventur):
            return self.redirect("/cockpit")
        con.execute("INSERT OR REPLACE INTO inventur_meldungen (inventur_id, location_id, von, zeit, unternehmen_id) VALUES (?, ?, ?, ?, ?)",
                    (inventur["id"], lid, von, inventur_jetzt(), unternehmen_jetzt()))
        con.commit()
        con.close()
        try:
            __import__("threading").Thread(target=send_push_notification, args=({"title": f"Inventur {location_label(lid)} fertig",
                             "body": f"{von or 'Das Team'} hat „{inventur['titel']}“ fertig gemeldet.", "url": f"/admin/inventur/ansicht?id={inventur['id']}"},), daemon=True).start()
        except Exception:
            pass
        self.redirect("/cockpit?msg=" + quote_plus("Danke! Die Inventur ist fertig gemeldet."))

    # ---------------------------------------------------------- Inventur (Admin)
    def show_admin_inventur(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        con = db()
        inventuren = con.execute("SELECT * FROM inventuren WHERE unternehmen_id=? ORDER BY stichtag DESC, id DESC", (unternehmen_jetzt(),)).fetchall()
        con.close()
        locations = get_locations()
        karten = []
        for inv in inventuren:
            zusammen = inventur_zusammenfassung(inv)
            orte = "".join(
                f'<span class="vw-marke {"gruen" if z["meldung"] else ("honig" if z["gezaehlt"] else "grau")}">{esc(location_label(lid))} {z["gezaehlt"]}/{z["sortiment"]}{" ✓" if z["meldung"] else ""}</span>'
                for lid, z in zusammen.items())
            wert = sum(z["wert"] for z in zusammen.values())
            gezaehlt_gesamt = sum(len([p for p in z["posten"] if (p["menge"] or 0) > 0]) for z in zusammen.values())
            warnung = (f" Die {gezaehlt_gesamt} gezählten Mengen sind dann weg."
                       if gezaehlt_gesamt else " Es ist noch nichts gezählt.")
            karten.append(f"""
            <div class="inv-karte-wrap">
            <a class="vw-karte vw-standort-karte" href="/admin/inventur/ansicht?id={inv['id']}">
                <span class="vw-karte-kopf"><h3>{esc(inv['titel'])}</h3><span class="vw-marke {'gruen' if inv['status'] == 'abgeschlossen' else 'blau'}">{'festgeschrieben' if invm.ist_festgeschrieben(inv) else ('abgeschlossen' if inv['status'] == 'abgeschlossen' else 'läuft')}</span></span>
                <span class="vw-klein">Stichtag {datetime.strptime(inv['stichtag'], '%Y-%m-%d').strftime('%d.%m.%Y')}{f' · Warenwert {inventur_euro(wert)}' if self.darf('einkaufspreise.sehen') else ''}</span>
                <span class="vw-merkmale">{orte}</span>
            </a>
            {'' if invm.ist_festgeschrieben(inv) else f"""<form method="post" action="/admin/inventur/status" class="inv-karte-loeschen"
                  data-vw-confirm="Inventur „{esc(inv['titel'])}“ löschen?{warnung} Das lässt sich nicht zurückholen.">
                <input type="hidden" name="inventur_id" value="{inv['id']}">
                <input type="hidden" name="aktion" value="loeschen">
                <button class="danger" type="submit">Löschen</button>
            </form>"""}
            </div>""")
        heute = berlin_now()
        monate = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
        orte_haken = "".join(
            f'<label class="vw-schalter"><input type="checkbox" name="standort_{esc(l["id"])}" value="1" checked><span>{esc(l["name"])}</span></label>' for l in locations)
        laeuft = [i for i in inventuren if i["status"] == "offen"]
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf('Inventur', 'Das Team zählt an jedem Standort am Handy – hier entsteht daraus das Inventurdokument.', '<a class="button" href="/admin/locations">‹ Standorte</a><button type="button" class="primary" data-dialog="neueInventur">+ Neue Inventur</button>')}
        <div class="vw-raster-3">{''.join(karten) or '<p class="vw-leer">Noch keine Inventur. Starte die erste mit „+ Neue Inventur“.</p>'}</div>
        <dialog class="vw-dialog" id="neueInventur">
            <div class="vw-dialog-kopf"><h3>Neue Inventur starten</h3><button type="button" class="vw-zu" data-schliessen aria-label="Schließen">×</button></div>
            <form method="post" action="/admin/inventur/neu" class="vw-formular">
                <div class="vw-zwei">
                    <label>Bezeichnung *<input name="titel" required maxlength="80" value="Inventur {monate[heute.month - 1]} {heute.year}"></label>
                    <label>Stichtag *<input type="date" name="stichtag" required value="{heute.strftime('%Y-%m-%d')}"></label>
                </div>
                <fieldset class="vw-feldgruppe"><legend>Welche Standorte zählen?</legend><div class="vw-schalter-raster">{orte_haken}</div></fieldset>
                <label>Hinweis fürs Team (optional)<textarea name="notiz" rows="2" maxlength="400" placeholder="z. B. Bitte auch Lager im Keller zählen."></textarea></label>
                {'<p class="vw-klein">Achtung: Es läuft schon eine Inventur. Die Standorte sehen dann nur die neueste.</p>' if laeuft else ''}
                <p class="vw-klein">Die Standorte sehen sofort einen Hinweis „Inventur“ und können loszählen. Gezählt wird ihr Sortiment.</p>
                <div class="vw-dialog-fuss"><button class="primary" type="submit">Inventur starten</button></div>
            </form>
        </dialog>
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite("Inventur", body)

    def show_admin_inventur_ansicht(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        iid = self.query_text(query, "id")
        inventur = inventur_holen(int(iid)) if iid.isdigit() else None
        if not inventur:
            return self.redirect("/admin/inventur?error=" + quote_plus("Inventur nicht gefunden."))
        zusammen = inventur_zusammenfassung(inventur)
        offen = inventur["status"] == "offen"
        zeigt = self.darf("einkaufspreise.sehen")      # AP09: Einkaufspreise und Inventurwerte nur für berechtigte Verwaltungsbenutzer
        festgeschrieben = invm.ist_festgeschrieben(inventur)

        def eur(wert):
            return inventur_euro(wert) if zeigt else "–"
        stichtag = datetime.strptime(inventur["stichtag"], "%Y-%m-%d").strftime("%d.%m.%Y")
        gesamt = sum(z["wert"] for z in zusammen.values())
        # Status je Standort
        status_karten = []
        for lid, z in zusammen.items():
            m = z["meldung"]
            stand = (f'<span class="vw-marke gruen">fertig gemeldet</span><small>{esc(m["von"] or "")} · {esc(m["zeit"])}</small>' if m else
                     (f'<span class="vw-marke honig">wird gezählt</span>' if z["gezaehlt"] or z["posten"] else '<span class="vw-marke grau">noch nicht begonnen</span>'))
            status_karten.append(f"""
            <section class="vw-karte inv-status-karte">
                <div class="vw-karte-kopf"><h3>{esc(location_label(lid))}</h3><b>{eur(z['wert'])}</b></div>
                <div class="inv-balken"><span style="width:{(100 * z['gezaehlt'] // z['sortiment']) if z['sortiment'] else 0}%"></span></div>
                <p class="vw-klein">{z['gezaehlt']} von {z['sortiment']} Artikeln gezählt{f" · {len([p for p in z['posten'] if p['product_id'] is None])} weitere" if any(p['product_id'] is None for p in z['posten']) else ''}</p>
                <div class="inv-stand">{stand}</div>
                <a class="button inv-nicht-drucken" href="/admin/inventur/zaehlen?id={inventur['id']}&standort={quote_plus(lid)}">Mengen ansehen / korrigieren</a>
            </section>""")
        # Dokument je Standort
        abschnitte = []
        for lid, z in zusammen.items():
            posten = [p for p in z["posten"] if (p["menge"] or 0) > 0]
            gruppen = {}
            for p in posten:
                gruppen.setdefault(p["kategorie"] or "Allgemein", []).append(p)
            zeilen = []
            for g in sorted(gruppen, key=lambda x: (x == "Weitere Artikel", x.lower())):
                summe = sum((p["menge"] or 0) * (p["einkaufspreis"] or 0) for p in gruppen[g])
                zeilen.append(f'<tr class="inv-gruppen-zeile"><th colspan="{5 if zeigt else 3}">{esc(g)}</th>{f"<th class=zahl>{eur(summe)}</th>" if zeigt else ""}</tr>')
                for p in gruppen[g]:
                    wert = (p["menge"] or 0) * p["einkaufspreis"] if p["einkaufspreis"] is not None else None
                    if offen and zeigt:
                        ek_zelle = (f'<input name="ekp_{p["id"]}" inputmode="decimal" class="inv-preis-feld" placeholder="–" '
                                    f'value="{zahl_kurz(p["einkaufspreis"]) if p["einkaufspreis"] is not None else ""}" '
                                    f'aria-label="Einkaufspreis {esc(p["name"])}">')
                    else:
                        ek_zelle = (eur(p["einkaufspreis"]) if p["einkaufspreis"] is not None
                                    else "<span class=inv-ohne-preis>kein Preis</span>")
                    lose_text = ""
                    if p["lose_menge"]:
                        lose_text = f'<br><small>{esc(inventur_menge_text(p["gebinde_ganz"]))} ganz + {esc(inventur_menge_text(p["lose_menge"]))} {esc(p["produkt_einheit"] or p["inhalt_einheit"] or "lose")} lose</small>'
                    grundlage = ""
                    if zeigt:
                        grundlage = (f'<td class="inv-klein">{esc(invm.grundlage_text(p))}</td>' if not offen else "")
                    wert_zelle = f'<td class="zahl">{eur(wert) if wert is not None else "–"}</td>' if zeigt else ""
                    ek_td = f'<td class="zahl">{ek_zelle}</td>' if zeigt else ""
                    zeilen.append(
                        f'<tr data-suche="{esc(" ".join([p["name"] or "", p["gebinde"] or "", p["kategorie"] or "", p["gezaehlt_von"] or ""]))}">'
                        f'<td>{esc(p["name"])}</td><td>{esc(p["gebinde"])}</td><td class="zahl"><b>{esc(inventur_menge_text(p["menge"]))}</b>{lose_text}</td>'
                        f'{ek_td}{grundlage}'
                        f'<td class="inv-klein">{esc(p["gezaehlt_von"])}</td>{wert_zelle}</tr>')
            produkte = inventur_produkte(lid)
            gezaehlte_ids = {p["product_id"] for p in z["posten"]}
            fehlen = [p for p in produkte if p["id"] not in gezaehlte_ids]
            fehlen_html = (f'<details class="vw-aufklapp inv-nicht-drucken"><summary>{len(fehlen)} Artikel nicht gezählt</summary><p class="vw-klein">'
                           + ", ".join(esc(p["name"]) for p in fehlen) + '</p></details>') if fehlen else ""
            ohne_preis = ""
            if zeigt and z["ohne_preis"]:
                ohne_preis = (f'<p class="vw-klein"><b>⚠ Bewertung unvollständig:</b> {len(z["ohne_preis"])} Artikel ohne verwertbaren Einkaufspreis – sie zählen nicht zum Warenwert.'
                              + (' Du kannst den EK hier direkt in die Spalte schreiben oder ihn im <a href="/admin/products">Sortiment</a> hinterlegen.' if offen else '') + '</p>')
            speichern = (f'<div class="vw-knopfreihe inv-nicht-drucken"><button class="primary" type="submit">Preise speichern</button>'
                         f'<span class="vw-klein">Ein hier eingetragener Preis gilt nur für diese Inventur und gewinnt gegen das Sortiment.</span></div>'
                         if (offen and zeigt) else "")
            kopf_spalten = ('<th>Artikel</th><th>Gebinde</th><th class="zahl">Menge</th>'
                            + ('<th class="zahl">EK je Gebinde (netto)</th>' + ('' if offen else '<th>Bewertungsgrundlage</th>') + '<th>gezählt von</th><th class="zahl">Wert</th>' if zeigt else '<th>gezählt von</th>'))
            spaltenzahl = (6 if offen else 7) if zeigt else 4
            summe_zeile = (f'<tr class="inv-summe"><th colspan="{spaltenzahl - 1}">Summe {esc(location_label(lid))}</th><th class="zahl">{eur(z["wert"])}</th></tr>' if zeigt else "")
            tabelle = f"""
                <div class="vw-tabelle-wrap"><table class="vw-tabelle inv-tabelle">
                    <tr>{kopf_spalten}</tr>
                    {''.join(zeilen) or f'<tr><td colspan="{spaltenzahl}" class="vw-leer">Noch nichts gezählt.</td></tr>'}
                    {summe_zeile}
                </table></div>
                {speichern}"""
            if offen and zeilen and zeigt:
                tabelle = (f'<form method="post" action="/admin/inventur/preise">'
                           f'<input type="hidden" name="inventur_id" value="{inventur["id"]}">'
                           f'<input type="hidden" name="standort" value="{esc(lid)}">{tabelle}</form>')
            abschnitte.append(f"""
            <section class="vw-karte inv-abschnitt">
                <div class="vw-karte-kopf"><h3>{esc(location_label(lid))}</h3><b>{eur(z['wert'])}</b></div>
                {ohne_preis}
                {tabelle}
                {fehlen_html}
            </section>""")
        uebersicht = "".join(f'<tr><td>{esc(location_label(lid))}</td><td class="zahl">{len([p for p in z["posten"] if (p["menge"] or 0) > 0])}</td>{f"<td class=zahl>{eur(z[chr(119)+chr(101)+chr(114)+chr(116)])}</td>" if zeigt else ""}</tr>' for lid, z in zusammen.items())
        aktionen = (f'<a class="button" href="/admin/inventur">‹ Alle Inventuren</a>'
                    f'<button type="button" class="button" onclick="window.print()">Drucken / PDF</button>'
                    f'<a class="button" href="/admin/inventur/export.csv?id={inventur["id"]}">Excel (CSV)</a>')
        status_form = f"""
        <section class="vw-karte inv-nicht-drucken">
            <div class="vw-knopfreihe">
                <form method="post" action="/admin/inventur/status" class="vw-inline-form"><input type="hidden" name="inventur_id" value="{inventur['id']}">
                    {f'<a class="primary button" href="/admin/inventur/pruefung?id={inventur["id"]}">Inventur abschließen …</a>' if offen else ('<span class="vw-marke gruen">festgeschrieben</span>' if festgeschrieben else '<input type="hidden" name="aktion" value="oeffnen"><button class="button" type="submit">Wieder öffnen</button>')}
                </form>
                {'' if festgeschrieben else f'<form method="post" action="/admin/inventur/status" class="vw-inline-form" data-vw-confirm="Inventur „{esc(inventur["titel"])}“ mit allen gezählten Mengen löschen?"><input type="hidden" name="inventur_id" value="{inventur["id"]}"><input type="hidden" name="aktion" value="loeschen"><button class="danger" type="submit">Löschen</button></form>'}
            </div>
            <p class="vw-klein">{'Solange die Inventur läuft, sieht das Team sie im Bereich „Mein Tag“ und kann zählen.' if offen else (f'Abgeschlossen am {esc(inventur["abgeschlossen"])}. Mengen, Einkaufspreise und Werte sind festgeschrieben und ändern sich nicht mehr.' if festgeschrieben else f'Abgeschlossen am {esc(inventur["abgeschlossen"])}. Das Team kann nichts mehr ändern.')}</p>
        </section>"""
        body = f"""
        {admin_meldungen(self.query_text(query, 'msg'), self.query_text(query, 'error'))}
        {admin_kopf(inventur['titel'], f"Stichtag {stichtag} · {'läuft' if offen else 'abgeschlossen'}", aktionen)}
        <div class="vw-raster-3 inv-nicht-drucken">{''.join(status_karten)}</div>
        {status_form}
        <section class="vw-karte inv-dokument-kopf">
            <div class="inv-druck-titel"><h2>Inventurdokument – {esc(inventur['titel'])}</h2><p>Opa Peters · Stichtag {stichtag}{'' if offen else ' · abgeschlossen ' + esc(inventur['abgeschlossen'])}</p></div>
            <h3>Zusammenfassung</h3>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle inv-tabelle">
                <tr><th>Standort</th><th class="zahl">Positionen</th>{'<th class="zahl">Warenwert (EK netto)</th>' if zeigt else ''}</tr>
                {uebersicht}
                {f'<tr class="inv-summe"><th>Gesamt</th><th></th><th class="zahl">{eur(gesamt)}</th></tr>' if zeigt else ''}
            </table></div>
            {f"""<p class="vw-klein">Warenwert = gezählte Menge × Einkaufspreis je Gebinde (netto){' – aktueller Stand, wird beim Abschließen festgeschrieben' if offen else ', festgeschrieben am ' + esc(inventur['abgeschlossen']) if festgeschrieben else ''}.</p>""" if zeigt else '<p class="vw-klein">Preise und Werte sehen nur Benutzer mit der Berechtigung für Einkaufspreise.</p>'}
        </section>
        <section class="vw-karte inv-nicht-drucken">
            {suchfeld("invSuche", "Artikel suchen – auch Teilwort, Zahl oder mit Tippfehler", ".inv-tabelle tr[data-suche]",
                      einheit="Positionen", titel_wahl="td:first-child", unter_wahl="td:nth-child(2)")}
        </section>
        {''.join(abschnitte)}
        <script src="/static/verwaltung.js?v={ASSET_VERSION}" defer></script>"""
        self.admin_seite(inventur["titel"], body)

    def show_admin_inventur_zaehlen(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        iid = self.query_text(query, "id")
        inventur = inventur_holen(int(iid)) if iid.isdigit() else None
        location = find_location(self.query_text(query, "standort"))
        if not inventur or not location or location["id"] not in inventur_standort_ids(inventur):
            return self.redirect("/admin/inventur?error=" + quote_plus("Inventur oder Standort nicht gefunden."))
        kopf = admin_kopf(f"{location['name']} – Mengen", f"{esc(inventur['titel'])} · Änderungen werden sofort gespeichert",
                          f'<a class="button" href="/admin/inventur/ansicht?id={inventur["id"]}">‹ Zum Inventurdokument</a>')
        body = f'{admin_meldungen(self.query_text(query, "msg"), self.query_text(query, "error"))}{kopf}<div class="inv-admin">{self.inventur_zaehl_html(inventur, location, admin=True)}</div>'
        self.admin_seite("Inventur korrigieren", body)

    def handle_admin_inventur_neu(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        titel = self.form_value(form, "titel").strip()[:80] or "Inventur"
        stichtag = self.form_value(form, "stichtag").strip()
        try:
            datetime.strptime(stichtag, "%Y-%m-%d")
        except ValueError:
            stichtag = berlin_now().strftime("%Y-%m-%d")
        orte = [l["id"] for l in get_locations() if self.form_value(form, f"standort_{l['id']}")]
        if not orte:
            return self.redirect("/admin/inventur?error=" + quote_plus("Bitte mindestens einen Standort auswählen."))
        con = db()
        iid = con.execute("INSERT INTO inventuren (titel, stichtag, standorte, notiz, erstellt, unternehmen_id) VALUES (?, ?, ?, ?, ?, ?)",
                          (titel, stichtag, ",".join(orte), self.form_value(form, "notiz").strip()[:400], inventur_jetzt(), unternehmen_jetzt())).lastrowid
        con.commit()
        con.close()
        self.redirect(f"/admin/inventur/ansicht?id={iid}&msg=" + quote_plus("Inventur gestartet. Die Standorte sehen jetzt „Inventur“ und können zählen."))

    def handle_admin_inventur_status(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        iid = self.form_value(form, "inventur_id").strip()
        aktion = self.form_value(form, "aktion")
        if not iid.isdigit():
            return self.redirect("/admin/inventur")
        uid = unternehmen_jetzt()
        inventur = inventur_holen(int(iid))
        if not inventur:
            return self.redirect("/admin/inventur?error=" + quote_plus("Inventur nicht gefunden."))
        con = db()
        try:
            if aktion == "loeschen":
                if invm.ist_festgeschrieben(inventur):
                    return self.redirect(f"/admin/inventur/ansicht?id={iid}&error=" + quote_plus("Eine abgeschlossene, festgeschriebene Inventur wird nie gelöscht."))
                con.execute("DELETE FROM inventur_posten WHERE inventur_id=? AND unternehmen_id=?", (int(iid), uid))
                con.execute("DELETE FROM inventur_meldungen WHERE inventur_id=? AND unternehmen_id=?", (int(iid), uid))
                con.execute("DELETE FROM inventuren WHERE id=? AND unternehmen_id=?", (int(iid), uid))
                con.commit()
                return self.redirect("/admin/inventur?msg=" + quote_plus("Inventur gelöscht."))
            if aktion == "abschliessen":
                if inventur["status"] == "abgeschlossen":
                    return self.redirect(f"/admin/inventur/ansicht?id={iid}&error=" + quote_plus("Die Inventur ist schon abgeschlossen."))
                # AP09: Prüfung vor dem Abschluss; offene Punkte nur mit ausdrücklicher Bestätigung
                befund = invm.pruefung(con, uid, inventur, inventur_produkte)
                if befund["probleme"] and self.form_value(form, "bestaetigt") != "1":
                    return self.redirect(f"/admin/inventur/pruefung?id={iid}&error=" + quote_plus("Bitte die offenen Punkte bestätigen, um trotzdem abzuschließen."))
                with dbk.transaktion(con):
                    invm.einfrieren(con, uid, int(iid), self.ap02_wer(), inventur_jetzt(),
                                    sortiment_von=inventur_produkte, befund_kennung=self.form_value(form, "befund_kennung"))
                text = "Inventur abgeschlossen. Mengen, Einkaufspreise und Werte sind jetzt festgeschrieben."
            else:
                if invm.ist_festgeschrieben(inventur):
                    return self.redirect(f"/admin/inventur/ansicht?id={iid}&error=" + quote_plus("Eine festgeschriebene Inventur lässt sich nicht wieder öffnen. Starten Sie bei Bedarf eine neue Inventur."))
                con.execute("UPDATE inventuren SET status='offen', abgeschlossen='' WHERE id=? AND unternehmen_id=?", (int(iid), uid))
                con.commit()
                text = "Inventur wieder geöffnet – das Team kann wieder zählen."
        except invm.InvFehler as fehler:
            return self.redirect(f"/admin/inventur/pruefung?id={iid}&error=" + quote_plus(str(fehler) or "Nicht möglich."))
        except sqlite3.IntegrityError as fehler:
            return self.redirect(f"/admin/inventur/ansicht?id={iid}&error=" + quote_plus(str(fehler) or "Nicht möglich."))
        finally:
            con.close()
        self.redirect(f"/admin/inventur/ansicht?id={iid}&msg=" + quote_plus(text))

    def show_admin_inventur_pruefung(self, query=None):
        """AP09: Was ist vor dem Abschluss noch offen? Der Abschluss geschieht erst hier, mit Bestätigung."""
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        iid = self.query_text(query, "id")
        inventur = inventur_holen(int(iid)) if iid.isdigit() else None
        if not inventur:
            return self.redirect("/admin/inventur?error=" + quote_plus("Inventur nicht gefunden."))
        if inventur["status"] == "abgeschlossen":
            return self.redirect(f"/admin/inventur/ansicht?id={iid}")
        con = db()
        befund = invm.pruefung(con, unternehmen_jetzt(), inventur, inventur_produkte)
        con.close()
        zeigt_preise = self.darf("einkaufspreise.sehen")
        karten = []
        for lid, z in befund["standorte"].items():
            punkte = []
            punkte.append(f'<li>{"✅" if z["fertig_gemeldet"] else "⚠️"} Standort hat {"fertig gemeldet" if z["fertig_gemeldet"] else "noch nicht fertig gemeldet"}</li>')
            punkte.append(f'<li>{"✅" if not z["nicht_gezaehlt"] else "⚠️"} {z["gezaehlt"]} von {z["sortiment"]} Artikeln gezählt'
                          + (f' – nicht gezählt: {esc(", ".join(z["nicht_gezaehlt"][:12]))}{"…" if len(z["nicht_gezaehlt"]) > 12 else ""}' if z["nicht_gezaehlt"] else "") + "</li>")
            if zeigt_preise:
                punkte.append(f'<li>{"✅" if not z["ohne_preis"] else "⚠️"} '
                              + ("alle gezählten Artikel sind bewertet" if not z["ohne_preis"] else
                                 f'{len(z["ohne_preis"])} gezählte Artikel lassen sich nicht bewerten – die Bewertung wäre unvollständig (sie zählen nicht zum Warenwert): '
                                 + esc("; ".join(f"{n}: {invm.HINWEISE.get(g, g)}" for n, g in z["luecken"][:10]))) + "</li>")
            karten.append(f'<section class="vw-karte"><h3>{esc(location_label(lid))}</h3><ul>{"".join(punkte)}</ul></section>')
        if befund["probleme"]:
            bestaetigung = ('<label class="vw-schalter"><input type="checkbox" name="bestaetigt" value="1" required><span>Ich habe die offenen Punkte gesehen und schließe trotzdem ab.</span></label>')
            text = "Es gibt offene Punkte. Sie können zurückgehen und nachzählen oder bewusst abschließen."
        else:
            bestaetigung = '<input type="hidden" name="bestaetigt" value="1">'
            text = "Alles ist gezählt und bewertet."
        form_html = (f'<section class="vw-karte"><p>{text}</p><p class="vw-klein">Beim Abschluss werden Mengen, Einkaufspreise und Werte <b>dauerhaft festgeschrieben</b>. '
                     f'Spätere Preisänderungen verändern diese Inventur nicht mehr, und sie lässt sich nicht wieder öffnen.</p>'
                     f'<form method="post" action="/admin/inventur/status" class="vw-formular"><input type="hidden" name="inventur_id" value="{inventur["id"]}">'
                     f'<input type="hidden" name="aktion" value="abschliessen"><input type="hidden" name="befund_kennung" value="{befund["kennung"]}">{bestaetigung}'
                     f'<div class="vw-knopfreihe"><button class="primary" type="submit">Inventur jetzt abschließen</button> '
                     f'<a class="button" href="/admin/inventur/ansicht?id={inventur["id"]}">Zurück zur Inventur</a></div></form></section>')
        body = (f'{admin_meldungen(self.query_text(query, "msg"), self.query_text(query, "error"))}'
                f'{admin_kopf("Vor dem Abschluss: " + inventur["titel"], "Prüfung der Zählung", "")}'
                f'<div class="vw-raster-3">{"".join(karten)}</div>{form_html}')
        self.admin_seite("Inventur abschließen", body)

    def handle_admin_inventur_preise(self):
        """EK je Gebinde direkt im Inventurdokument eintragen (gilt nur fuer diese Inventur)."""
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        iid = self.form_value(form, "inventur_id").strip()
        if not iid.isdigit():
            return self.redirect("/admin/inventur")
        inventur = inventur_holen(int(iid))
        if inventur and not self.darf("einkaufspreise.sehen"):
            return self.redirect(f"/admin/inventur/ansicht?id={iid}&error=" + quote_plus("Für Einkaufspreise fehlt die Berechtigung."))
        if not inventur or inventur["status"] == "abgeschlossen":
            return self.redirect(f"/admin/inventur/ansicht?id={iid}&error="
                                 + quote_plus("Die Inventur ist abgeschlossen – Preise lassen sich nicht mehr ändern."))
        con = db()
        erlaubt = {str(p["id"]): p for p in inventur_posten(int(iid), self.form_value(form, "standort") or None)}
        gesetzt = geloescht = 0
        unlesbar = []
        for feld, rohwert in form.items():
            if not feld.startswith("ekp_"):
                continue
            posten_id = feld[4:]
            posten = erlaubt.get(posten_id)
            if not posten:
                continue
            text_wert = (rohwert if isinstance(rohwert, str) else "").strip()
            preis = inventur_zahl(text_wert)
            if preis is None:
                if text_wert:
                    # Tippfehler wie "12,5o" – lieber nichts anfassen und sagen, was war
                    unlesbar.append(posten["name"])
                    continue
                # Feld geleert -> wieder der Preis aus dem Sortiment (oder gar keiner)
                if posten["preis_manuell"]:
                    con.execute("UPDATE inventur_posten SET einkaufspreis=NULL, preis_manuell=0 WHERE id=? AND unternehmen_id=?", (posten_id, unternehmen_jetzt()))
                    geloescht += 1
                continue
            if preis < 0:
                unlesbar.append(posten["name"])
                continue
            if posten["preis_manuell"] and posten["einkaufspreis"] == preis:
                continue
            con.execute("UPDATE inventur_posten SET einkaufspreis=?, preis_manuell=1 WHERE id=? AND unternehmen_id=?", (preis, posten_id, unternehmen_jetzt()))
            gesetzt += 1
        con.commit()
        con.close()
        teile = []
        if gesetzt:
            teile.append(f"{gesetzt} Preis(e) gespeichert")
        if geloescht:
            teile.append(f"{geloescht} wieder aus dem Sortiment")
        text = ", ".join(teile) + "." if teile else "Keine Änderung – es war nichts Neues eingetragen."
        if unlesbar:
            fehler = "Nicht gespeichert, bitte als Zahl eintragen: " + ", ".join(unlesbar[:6]) + ("…" if len(unlesbar) > 6 else "")
            return self.redirect(f"/admin/inventur/ansicht?id={iid}&error=" + quote_plus(fehler))
        self.redirect(f"/admin/inventur/ansicht?id={iid}&msg=" + quote_plus(text))

    def show_admin_inventur_csv(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        iid = self.query_text(query, "id")
        inventur = inventur_holen(int(iid)) if iid.isdigit() else None
        if not inventur:
            return self.redirect("/admin/inventur")
        zeigt = self.darf("einkaufspreise.sehen")      # AP09: ohne dieses Recht gibt es keine Preise und Werte im Export
        import csv
        import io as _io
        puffer = _io.StringIO()
        w = csv.writer(puffer, delimiter=";")
        w.writerow(["Inventur", inventur["titel"], "Stichtag", datetime.strptime(inventur["stichtag"], "%Y-%m-%d").strftime("%d.%m.%Y"),
                    "Stand", "festgeschrieben" if invm.ist_festgeschrieben(inventur) else ("abgeschlossen" if inventur["status"] == "abgeschlossen" else "läuft noch")])
        luecken_n = (inventur["wert_luecken"] if "wert_luecken" in inventur.keys() else 0) or 0
        if zeigt and luecken_n:
            w.writerow([f"BEWERTUNG UNVOLLSTÄNDIG: {luecken_n} gezählte Artikel ohne verwertbaren Einkaufspreis, nicht in der Summe"])
        w.writerow([])
        kopf = ["Standort", "Warengruppe", "Artikel", "Gebinde (Einheit)", "Menge in Gebinden", "ganze Gebinde", "lose Menge"]
        if zeigt:
            kopf += ["EK je Gebinde netto", "Bewertungsgrundlage", "Wert netto"]
        w.writerow(kopf + ["gezählt von", "geändert"])

        def de(z):
            return "" if z is None else f"{z:.2f}".replace(".", ",")
        gesamt = 0
        for lid, z in inventur_zusammenfassung(inventur).items():
            for p in z["posten"]:
                if not (p["menge"] or 0) > 0:
                    continue
                wert = (p["menge"] or 0) * p["einkaufspreis"] if p["einkaufspreis"] is not None else None
                zeile = [location_label(lid), p["kategorie"], p["name"], p["gebinde"], inventur_menge_text(p["menge"]),
                         inventur_menge_text(p["gebinde_ganz"]) if p["gebinde_ganz"] is not None else "", inventur_menge_text(p["lose_menge"]) if p["lose_menge"] else ""]
                if zeigt:
                    zeile += [de(p["einkaufspreis"]), invm.grundlage_text(p), de(wert)]
                w.writerow(zeile + [p["gezaehlt_von"], p["geaendert"]])
            if zeigt:
                w.writerow([f"Summe {location_label(lid)}", "", "", "", "", "", "", "", "", de(z["wert"])])
            gesamt += z["wert"]
        if zeigt:
            w.writerow(["Gesamt", "", "", "", "", "", "", "", "", de(gesamt)])
        daten = ("\ufeff" + puffer.getvalue()).encode("utf-8")
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", f"Inventur_{inventur['stichtag']}_{inventur['titel']}")[:80] + ".csv"
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(daten)

    # Diese Adressen schützen sich selbst: die Webshop-Schnittstelle über
    # eine Signatur, der Produktionsauftrag über ein Token. Sie kommen von
    # einem Server, nicht aus einem Formular, und haben kein Merkmal.
    CSRF_AUSNAHMEN = ("/api/webshop-bestellung", "/api/production-job", "/api/shop/wordpress-sperrtage", "/api/shop/wordpress-abgleich", "/api/shop/wordpress-bestellstand")

    def do_POST(self):
        # AP13: ein eingeschränktes Konto, das auf einen fremden Standort schreiben will, bekommt eine klare Absage statt eines Verbindungsabbruchs
        try:
            return self._do_post_innen()
        except PermissionError as e:
            return self.send_html(page("Kein Zugriff", f"<div class='error box narrow'><p>{esc(str(e) or 'Dafür fehlt die Berechtigung.')}</p>"
                                       "<p><a class=\"button\" href=\"/admin\">Zur Übersicht</a></p></div>", admin=self.is_admin()), 403)

    def _do_post_innen(self):
        parsed = urlparse(self.path)
        path = parsed.path
        self.unternehmen_der_anfrage_setzen()
        maybe_run_auto_time_export()
        if path.startswith("/admin") and self.notzugang_gesperrt(path):
            return self.notzugang_abweisen()
        if path not in self.CSRF_AUSNAHMEN:
            # AP02 (Befund S6): eine ändernde Anfrage muss nachweisen, dass
            # sie von unserer eigenen Seite kommt.
            self._op_form_puffer = None
            formularwert = ""
            inhalt = self.headers.get("Content-Type", "")
            if inhalt.startswith(("application/x-www-form-urlencoded", "multipart/form-data")):
                try:
                    self._op_form_puffer = self.read_form()
                    formularwert = self.form_value(self._op_form_puffer, sich.FORMULAR_FELD)
                except RequestTooLarge as zu_gross:
                    return self.send_html(page(
                        "Datei zu groß",
                        f"<div class='error box narrow'>{esc(zu_gross)}</div>",
                        admin=self.is_admin(), buyer_key=self.current_buyer_key(),
                    ), 413)
            in_ordnung, grund = sich.csrf_pruefen(
                formularwert, self.headers, OEFFENTLICHE_ADRESSE, self.sitzungs_id(), inhalt
            )
            if not in_ordnung:
                sich.protokollieren(
                    "unbekannt", "sicherheit", path, "Anfrage ohne Sicherheitsmerkmal",
                    nachher=grund, quelle="csrf",
                )
                if inhalt.startswith("application/json"):
                    return self.send_json({"ok": False, "fehler": grund}, status=403)
                return self.send_html(page(
                    "Nicht ausgeführt",
                    f"<div class='error box narrow'><p>{esc(grund)}</p>"
                    "<p><a class=\"button\" href=\"/\">Zur Startseite</a></p></div>",
                    admin=self.is_admin(), buyer_key=self.current_buyer_key(),
                ), 403)
        if path.startswith(SPERRE_AUSNAHMEN):
            return self._post_verteilen(parsed, path)
        if path == "/api/webshop-bestellung":
            # Eine Bestellung der Webseite wartet höchstens wenige Sekunden auf die Schreibsperre (z. B. während einer
            # Datensicherung). Danach wird sie unterschrieben zwischengespeichert, statt dass die Webseite in eine
            # Zeitüberschreitung läuft – nachgeholt wird automatisch.
            if SCHREIB_SPERRE.acquire(timeout=WEBSHOP_SPERRE_WARTEN):
                try:
                    return self._post_verteilen(parsed, path)
                finally:
                    SCHREIB_SPERRE.release()
            return self.handle_webshop_bestellung(nur_puffern=True)
        with SCHREIB_SPERRE:
            return self._post_verteilen(parsed, path)

    def _post_verteilen(self, parsed, path):
        try:
            if path == "/login":
                return self.handle_buyer_login()
            if path.startswith("/admin") and self.ap09_rechte_fehlen(path):
                return self.redirect("/admin?error=" + quote_plus("Dafür fehlt die Berechtigung."))
            benoetigt = self.ap05_recht_fuer(path)
            if benoetigt and self.is_admin() and not self.darf(benoetigt):
                return self.redirect("/admin?error=" + quote_plus("Dafür fehlt die Berechtigung."))
            if path == vmk.AKTION:                   # Mailkonten speichern (nur Kontennamen, keine Zugangsdaten)
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vmk.aktion(self, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path == vsys.AKTION:                  # AP13: Aktualisierungswunsch (nur Entwicklungsinstanz; schreibt nur eine Anforderungsdatei)
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vsys.aktion(self, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path in vap12.AKTIONEN:               # AP12: Meldungen lesen, Einstellungen, Geräte
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vap12.aktion(self, path, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path in ("/api/benachrichtigungen/geraet", "/api/benachrichtigungen/geraet/entfernen"):
                return self.ap12_api_post(path)
            if path in vap11.AKTIONEN:               # AP11: Personalverwaltung (Rechte oben zentral geprüft, in der Aktion noch einmal)
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vap11.aktion(self, path, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path in ALTE_PERSONALAKTIONEN:        # AP11: alte Schreibwege (Löhne im Klartext, Zeiten überschreiben/löschen) sind abgeschaltet
                return self.ap02_zurueck(ALTE_PERSONALSEITEN.get(path, "/admin/personal"), fehler="Diese alte Funktion gibt es nicht mehr. Bitte den Bereich „Personal“ verwenden (Änderungen bleiben dort nachvollziehbar).")
            if path in vap10.AKTIONEN:               # AP10: auch die alten Buchungs-/Monats-/Leeren-Adressen laufen jetzt über die geprüften Wege
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vap10.aktion(self, path, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path in vap.AKTIONEN:                 # AP09
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vap.aktion(self, path, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path in vbw.AKTIONEN:
                return self.ap05_aktion(path)
            if path.startswith("/api/shop/"):        # AP06: öffentlich, durch Herkunftsprüfung, Marke und Ratenbegrenzung geschützt
                return sho.api_post(self, path)
            if path in vau.AKTIONEN:                 # AP07
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vau.aktion(self, path, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path in vpr.AKTIONEN:                 # AP08
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vpr.aktion(self, path, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path == "/standort/produktion/aktion":
                return self.ap08_standort_aktion()
            if path in ("/standort/auftrag/abholung", "/standort/auftrag/aenderung"):
                return self.ap07_standort_aktion(path)
            if path in vos.AKTIONEN:                 # AP06
                if not self.is_admin():
                    return self.redirect("/admin/login")
                ziel, msg, fehler = vos.aktion(self, path, self.read_form(), self.ap02_wer())
                return self.ap02_zurueck(ziel, msg, fehler)
            if path == "/admin/ersteinrichtung":
                return self.handle_ersteinrichtung()
            if path.startswith(AP02_VORSILBEN):
                return self.ap02_aktion(path)
            if path.startswith(AP04_VORSILBEN):
                return self.ap04_aktion(path)
            if path == "/cart-draft":
                return self.handle_cart_draft()
            if path == "/cockpit/task":
                return self.handle_cockpit_task_state()
            if path == "/cockpit/order-state":
                return self.handle_cockpit_order_state()
            if path == "/cockpit/production-job":
                return self.handle_cockpit_production_job_state()
            if path == "/messages/send":
                return self.handle_location_message_send()
            if path == "/api/production-job":
                return self.handle_api_production_job()
            if path == "/api/webshop-bestellung":
                return self.handle_webshop_bestellung()
            if path == "/admin/kundenbestellung/status":
                return self.handle_kundenbestellung_status()
            if path == "/admin/kundenbestellung/notiz":
                return self.handle_kundenbestellung_notiz()
            if path == "/admin/kundenbestellung/produktionsauftrag":
                return self.handle_kundenbestellung_produktionsauftrag()
            if path == "/admin/kundenbestellung/loeschen":
                return self.handle_kundenbestellung_loeschen()
            if path == "/admin/kundenbestellungen/abgleich":
                return self.handle_bestellabgleich()
            if path == "/push/subscribe":
                return self.handle_push_subscribe()
            if path == "/push/unsubscribe":
                return self.handle_push_unsubscribe()
            if path == "/order":
                return self.handle_order()
            if path == "/time":      # AP11: abgelöst
                return self.redirect("/standort/zeit")
            if path == "/standort/zeit/aktion":
                return self.ap11_standort_aktion()
            if path in ("/inventur/menge", "/admin/inventur/menge"):
                return self.handle_inventur_menge()
            if path == "/inventur/frei":
                return self.handle_inventur_frei()
            if path == "/inventur/frei-loeschen":
                return self.handle_inventur_frei(loeschen=True)
            if path == "/inventur/fertig":
                return self.handle_inventur_fertig()
            if path == "/admin/inventur/neu":
                return self.handle_admin_inventur_neu()
            if path == "/admin/inventur/status":
                return self.handle_admin_inventur_status()
            if path == "/admin/inventur/preise":
                return self.handle_admin_inventur_preise()
            if path == "/admin/login":
                return self.handle_admin_login()
            if path == "/admin/push/test":
                return self.handle_admin_push_test()
            if path == "/admin/add-product":
                return self.handle_add_product()
            if path == "/admin/update-product":
                return self.handle_update_product()
            if path == "/admin/bulk-products":
                return self.handle_bulk_products()
            if path == "/admin/orders/combined-pdf":
                return self.handle_combined_order_pdf()
            if path == "/admin/einkauf/pdf":
                return self.handle_einkauf_pdf()
            if path == "/admin/einkauf/erledigt":
                return self.handle_einkauf_erledigt()
            if path == "/admin/orders/status":
                return self.handle_order_status()
            if path == "/admin/orders/delete":
                return self.handle_delete_orders()
            if path == "/admin/order-items/status":
                return self.handle_order_item_status()
            if path == "/admin/order-items/delete":
                return self.handle_delete_order_items()
            if path == "/admin/delete-product":
                return self.handle_delete_product()
            if path == "/admin/add-category":
                return self.handle_add_category()
            if path == "/admin/rename-category":
                return self.handle_rename_category()
            if path == "/admin/import-confirm":
                return self.handle_import_confirm()
            if path == "/admin/delete-category":
                return self.handle_delete_category()
            if path == "/admin/import-products":
                return self.handle_import_products()
            if path == "/admin/settings":
                return self.handle_settings()
            if path == "/admin/cockpit-content":
                return self.handle_admin_cockpit_content()
            if path == "/admin/aufgaben/neu":
                return self.handle_aufgaben("neu")
            if path == "/admin/aufgaben/gruppe":
                return self.handle_aufgaben_gruppe()
            if path == "/admin/aufgaben/gruppe-loeschen":
                return self.handle_aufgaben_gruppe(loeschen=True)
            if path == "/admin/aufgaben/speichern":
                return self.handle_aufgaben("speichern")
            if path == "/admin/aufgaben/loeschen":
                return self.handle_aufgaben("loeschen")
            if path == "/admin/messages/reply":
                return self.handle_admin_message_reply()
            if path == "/admin/locations":
                return self.handle_locations()
            if path == "/admin/visibility":
                return self.handle_visibility()
            if path == "/admin/location/speichern":
                return self.handle_location_speichern()
            if path == "/admin/location/neu":
                return self.handle_location_neu()
            if path == "/admin/location/loeschen":
                return self.handle_location_loeschen()
            if path == "/admin/settings/testmail":
                return self.handle_test_mail()
            if path == "/admin/settings/tagesmail":
                return self.handle_tagesmail_jetzt()
            if path == "/admin/buchhaltung/abholen":
                return self.handle_bh_abholen()
            if path == "/admin/buchhaltung/quelle/speichern":
                return self.handle_bh_quelle("speichern")
            if path == "/admin/buchhaltung/quelle/testen":
                return self.handle_bh_quelle("testen")
            if path == "/admin/buchhaltung/quelle/aktiv":
                return self.handle_bh_quelle("aktiv")
            if path == "/admin/buchhaltung/quelle/loeschen":
                return self.handle_bh_quelle("loeschen")
            if path == "/admin/buchhaltung/einstellungen":
                return self.handle_bh_einstellungen()
            if path == "/admin/buchhaltung/lieferant/immer":
                return self.handle_bh_lieferant_immer()
            if path == "/admin/buchhaltung/leeren":
                return self.handle_bh_leeren()
            if path == "/admin/buchhaltung/buchung/sammel":
                return self.handle_bh_sammel()
            if path == "/admin/buchhaltung/uebersprungen/uebernehmen":
                return self.handle_bh_uebersprungen()
            if path == "/admin/buchhaltung/quelle/neu-durchsuchen":
                return self.handle_bh_neu_durchsuchen()
            if path == "/admin/buchhaltung/beleg/upload":
                return self.handle_bh_beleg_upload()
            if path == "/admin/buchhaltung/beleg/speichern":
                return self.handle_bh_beleg_speichern()
            if path == "/admin/buchhaltung/beleg/urteil":
                return self.handle_bh_beleg_urteil()
            if path == "/admin/buchhaltung/beleg/urteil-sammel":
                return self.handle_bh_urteil_sammel()
            if path == "/admin/buchhaltung/erkennung/neu-pruefen":
                return self.handle_bh_erkennung("neu-pruefen")
            if path == "/admin/buchhaltung/erkennung/regel-loeschen":
                return self.handle_bh_erkennung("regel-loeschen")
            if path == "/admin/buchhaltung/konto/upload":
                return self.handle_bh_konto_upload()
            if path == "/admin/buchhaltung/buchung/zuordnen":
                return self.handle_bh_buchung("zuordnen")
            if path == "/admin/buchhaltung/buchung/loesen":
                return self.handle_bh_buchung("loesen")
            if path == "/admin/buchhaltung/buchung/kein-beleg":
                return self.handle_bh_buchung("kein-beleg")
            if path == "/admin/buchhaltung/regel/neu":
                return self.handle_bh_buchung("regel-neu")
            if path == "/admin/buchhaltung/buchung/anfordern":
                return self.handle_bh_anfordern()
            if path == "/admin/buchhaltung/regel/loeschen":
                return self.handle_bh_buchung("regel-loeschen")
            if path == "/admin/buchhaltung/monat/abschliessen":
                return self.handle_bh_monat("abschliessen")
            if path == "/admin/buchhaltung/monat/oeffnen":
                return self.handle_bh_monat("oeffnen")
            if path == "/beleg":
                return self.handle_beleg_foto()
            if path == "/admin/preisliste/pruefen":
                return self.handle_preisliste_pruefen()
            if path == "/admin/preisliste/uebernehmen":
                return self.handle_preisliste_uebernehmen()
            if path == "/admin/kalkulation/einstellungen":
                return self.handle_kalk_einstellungen()
            if path == "/admin/kalkulation/rezept/neu":
                return self.handle_kalk_rezept("neu")
            if path == "/admin/kalkulation/rezept/speichern":
                return self.handle_kalk_rezept("speichern")
            if path == "/admin/kalkulation/rezept/loeschen":
                return self.handle_kalk_rezept("loeschen")
            if path == "/admin/kalkulation/rezept/preis":
                return self.handle_kalk_rezept("preis")
            if path == "/admin/kalkulation/rezept/shop":
                return self.handle_kalk_rezept("shop")
            if path == "/admin/kalkulation/zutat/speichern":
                return self.handle_kalk_zutat("speichern")
            if path == "/admin/kalkulation/zutat/loeschen":
                return self.handle_kalk_zutat("loeschen")
            if path == "/admin/kalkulation/preise/import":
                return self.handle_kalk_preise_import()
            if path == "/admin/kalkulation/preise/speichern":
                return self.handle_kalk_preise_speichern()
            self.send_error(404)
        except RequestTooLarge as exc:
            self.send_html(page("Datei zu groß", f"<div class='error box narrow'>{esc(exc)}</div>", admin=self.is_admin(), buyer_key=self.current_buyer_key()), 413)

    def handle_buyer_login(self):
        form = self.read_form()
        requested_open_location = self.form_value(form, "open_location").strip()
        buyer_key = self.form_value(form, "buyer_key").strip()
        pin = self.form_value(form, "pin").strip()
        location = find_location(buyer_key)
        # AP02: Fehlversuche werden gezählt und gebremst (Befund S5)
        warten = sich.gebremst(f"standort:{buyer_key}")
        if warten:
            return self.show_buyer_login(
                f"Zu viele Fehlversuche. Bitte {warten} Sekunden warten."
            )
        if not location:
            sich.versuch_merken(f"standort:{buyer_key}", "standort", False)
            return self.show_buyer_login("Falscher Standort oder falsches Standort-Passwort.")
        richtig, meldung = standort_passwort_pruefen(location, pin)
        if not richtig:
            sich.versuch_merken(f"standort:{buyer_key}", "standort", False)
            return self.show_buyer_login(meldung)
        if not (location_can_order(location) or location_can_time(location)):
            return self.show_buyer_login("Für diese Rolle ist aktuell kein Bereich freigeschaltet.")
        sich.versuch_merken(f"standort:{buyer_key}", "standort", True)
        geraet_id = self.cookie_wert("geraet")
        if geraet_id and not sich.geraet(geraet_id):
            geraet_id = ""
        if not geraet_id:
            geraet_id = sich.geraet_anlegen(
                f"Gerät {location_label(buyer_key)}", art="standort",
                standort=buyer_key,
                unternehmen_id=mand.unternehmen_von_standort(buyer_key),
                browser=self.headers.get("User-Agent", ""),
            )
        else:
            sich.geraet_gesehen(geraet_id, self.headers.get("User-Agent", ""))
        sitzungs_id = sich.sitzung_anlegen(
            "standort", standort=buyer_key,
            unternehmen_id=mand.unternehmen_von_standort(buyer_key),
            geraet_id=geraet_id, browser=self.headers.get("User-Agent", ""),
        )
        sich.protokollieren(
            f"Standort {location_label(buyer_key)}", "anmeldung", buyer_key,
            "Standort angemeldet", quelle="standort-login",
            unternehmen_id=mand.unternehmen_von_standort(buyer_key),
        )
        self.send_response(303)
        self.setze_sitzungs_cookie("buyer", sitzungs_id)
        self.send_header(
            "Set-Cookie",
            f"geraet={geraet_id}; HttpOnly; SameSite=Lax; Path=/; Max-Age=31536000"
            + ("; Secure" if self.sicher() else ""),
        )
        self.send_header("Location", "/cockpit")
        self.end_headers()

    def handle_cockpit_task_state(self):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        form = self.read_form()
        task_id = self.form_value(form, "task_id").strip()
        state = self.form_value(form, "state", "open").strip()
        completed_by = self.form_value(form, "completed_by").strip()
        valid_ids = {task["id"] for task in normalize_cockpit_tasks((location or {}).get("cockpit_tasks", []))}
        if task_id not in valid_ids:
            return self.redirect("/cockpit?msg=" + quote_plus("Aufgabe wurde nicht gefunden."))
        person_id = ""
        pin = self.form_value(form, "pin").strip()
        if state == "done" and (pin or bw.pflicht_aktiv()):
            # AP07 §12: Erledigen mit persönlicher PIN – gespeichert wird die dauerhafte Personenkennung
            person, fehler, _ = bw.pin_zuordnen(pin, buyer_key)
            if not person:
                return self.redirect("/cockpit?msg=" + quote_plus(fehler or "Die PIN stimmt nicht."))
            completed_by, person_id = person["name"], person["id"]
        elif state == "done" and completed_by not in get_time_employee_names(True):
            return self.redirect("/cockpit?msg=" + quote_plus("Bitte auswählen, wer die Aufgabe erledigt hat."))
        elif state == "done":
            person_id = mit.id_zu_name(completed_by) or ""
        set_cockpit_state(buyer_key, "task", task_id, state, completed_by if state == "done" else "", person_id)
        return self.redirect("/cockpit")

    def handle_cockpit_order_state(self):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        form = self.read_form()
        order_id = self.form_value(form, "order_id").strip()
        state = self.form_value(form, "state", "open").strip()
        valid_ids = {item["id"] for item in normalize_cockpit_orders((location or {}).get("cockpit_orders", []))}
        if order_id not in valid_ids:
            return self.redirect("/cockpit?msg=" + quote_plus("Bestellinformation wurde nicht gefunden."))
        set_cockpit_state(buyer_key, "order", order_id, state)
        return self.redirect("/cockpit")

    def handle_location_message_send(self):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location:
            return self.redirect("/login")
        form = self.read_form()
        recipient_name = self.form_value(form, "recipient_name").strip()
        message = self.form_value(form, "message").strip()
        if recipient_name not in get_time_employee_names(True):
            return self.redirect("/messages/select")
        if not message:
            return self.redirect("/messages?recipient=" + quote_plus(recipient_name) + "&error=" + quote_plus("Bitte eine Nachricht eingeben."))
        create_cockpit_message(location["id"], recipient_name, "location", location["name"], message)
        send_push_notification({
            "title": "Neue Nachricht",
            "body": f"{location['name']} an {recipient_name}: {message[:90]}",
            "url": "/admin/messages",
            "tag": f"message-{location['id']}-{normalize_text_key(recipient_name)}",
        })
        return self.redirect("/messages?recipient=" + quote_plus(recipient_name) + "&msg=" + quote_plus("Nachricht wurde gesendet."))

    def handle_admin_message_reply(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        location_id = self.form_value(form, "location_id").strip()
        recipient_name = self.form_value(form, "recipient_name").strip()
        message = self.form_value(form, "message").strip()
        if not find_location(location_id):
            return self.redirect("/admin/messages?error=" + quote_plus("Standort wurde nicht gefunden."))
        if not recipient_name or not message:
            return self.redirect("/admin/messages?location=" + quote_plus(location_id) + "&recipient=" + quote_plus(recipient_name) + "&error=" + quote_plus("Bitte eine Antwort eingeben."))
        create_cockpit_message(location_id, recipient_name, "admin", "Backend", message)
        return self.redirect("/admin/messages?location=" + quote_plus(location_id) + "&recipient=" + quote_plus(recipient_name) + "&msg=" + quote_plus("Antwort wurde gesendet."))

    def handle_cockpit_production_job_state(self):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location or not (is_production_location(location) or is_schwarzenbek_location(location)):
            return self.redirect("/cockpit?msg=" + quote_plus("Produktionsauftrag wurde nicht gefunden."))
        form = self.read_form()
        job_id = self.form_value(form, "job_id").strip()
        state = self.form_value(form, "state", "open").strip()
        completed_by = self.form_value(form, "completed_by").strip()
        if job_id in prod.alt_verknuepfte_ids():
            return self.redirect("/cockpit?msg=" + quote_plus("Dieser Auftrag wird jetzt in der neuen Produktionsübersicht geführt (Menü „Produktion“)."))
        owner_location = location if is_production_location(location) else find_production_job_owner(job_id)
        valid_ids = {item["id"] for item in normalize_production_jobs((owner_location or {}).get("production_jobs", []))}
        if not owner_location or job_id not in valid_ids:
            return self.redirect("/cockpit?msg=" + quote_plus("Produktionsauftrag wurde nicht gefunden."))
        if state == "started" and not completed_by:
            return self.redirect("/cockpit?msg=" + quote_plus("Bitte eintragen, wer den Auftrag angefangen hat."))
        if state == "done" and not completed_by:
            previous = get_cockpit_state_details(owner_location["id"]).get(("production_job", job_id), {})
            completed_by = previous.get("completed_by", "")
        set_cockpit_state(owner_location["id"], "production_job", job_id, state, completed_by)
        return self.redirect("/cockpit")

    def handle_api_production_job(self):
        if not COCKPIT_API_TOKEN:
            return self.send_json({"ok": False, "error": "Schnittstelle ist nicht eingerichtet."}, 403)
        auth = self.headers.get("Authorization", "")
        api_key = self.headers.get("X-API-Key", "")
        expected = f"Bearer {COCKPIT_API_TOKEN}"
        if not (hmac.compare_digest(auth, expected) or hmac.compare_digest(api_key, COCKPIT_API_TOKEN)):
            return self.send_json({"ok": False, "error": "Nicht erlaubt."}, 401)
        payload = self.read_json_payload(max_bytes=64 * 1024)
        section = str(payload.get("section") or "").strip().lower()
        customer_name = str(payload.get("customer_name") or payload.get("name") or payload.get("title") or "").strip()
        order_text = str(payload.get("order_text") or payload.get("what") or payload.get("title") or "").strip()
        title = customer_name or order_text
        due_date = str(payload.get("due_date") or "").strip()
        note = str(payload.get("note") or "").strip()
        location_hint = str(payload.get("location") or "produktion").strip()
        if section not in PRODUCTION_SECTIONS:
            return self.send_json({"ok": False, "error": "Bereich muss backen, eisvitrinen oder eistorten sein."}, 400)
        if not title:
            return self.send_json({"ok": False, "error": "Name oder bestellter Inhalt fehlt."}, 400)
        if not is_valid_iso_date(due_date):
            return self.send_json({"ok": False, "error": "Datum muss im Format JJJJ-MM-TT angegeben werden."}, 400)
        locations = get_locations()
        target_location = None
        normalized_hint = normalize_text_key(location_hint)
        for location in locations:
            if normalize_text_key(location.get("id", "")) == normalized_hint or normalize_text_key(location.get("name", "")) == normalized_hint:
                target_location = location
                break
        if not target_location:
            for location in locations:
                if is_production_location(location):
                    target_location = location
                    break
        if not target_location:
            return self.send_json({"ok": False, "error": "Standort Produktion wurde nicht gefunden."}, 404)
        job = {
            "id": make_cockpit_item_id("production"),
            "section": section,
            "title": title,
            "customer_name": customer_name,
            "order_text": order_text,
            "due_date": due_date,
            "note": note,
            "active": True,
            "source": str(payload.get("source") or "api").strip()[:40] or "api",
        }
        updated_locations = []
        for location in locations:
            if location["id"] == target_location["id"]:
                jobs = normalize_production_jobs(location.get("production_jobs", []))
                jobs.append(job)
                location = dict(location)
                location["production_jobs"] = normalize_production_jobs(jobs)
            updated_locations.append(location)
        save_locations(updated_locations)
        try:
            prod.alt_nachziehen("Schnittstelle")     # nur wenn die Übernahme als laufend eingeschaltet ist
        except Exception as fehler:
            print("Produktion: Nachziehen aus dem alten Plan fehlgeschlagen:", fehler, flush=True)
        return self.send_json({"ok": True, "id": job["id"], "location": target_location["name"]})

    def handle_admin_login(self):
        """Anmeldung in der Verwaltung.

        Zwei Wege: ein persönliches Konto mit E-Mail und Passwort (AP02), oder
        – solange noch kein Konto angelegt ist – die bisherige Admin-PIN als
        Notzugang. Beides zählt Fehlversuche und legt eine Sitzung an, die
        abläuft und sich widerrufen lässt.
        """
        form = self.read_form()
        email = self.form_value(form, "email").strip().lower()
        passwort = self.form_value(form, "passwort")
        pin = self.form_value(form, "pin")
        code = self.form_value(form, "code").strip()
        browser = self.headers.get("User-Agent", "")

        if email:
            person, grund = sich.anmelden(email, passwort, browser=browser)
            if not person:
                return self.show_admin_login(grund)
            geraet_id = self.cookie_wert("geraet")
            vertraut = sich.geraet_vertraut(geraet_id, person["id"])
            if person["totp_aktiv"] and not vertraut:
                if not code:
                    return self.show_admin_login(
                        "Bitte zusätzlich den Code aus der Authenticator-App eingeben.",
                        email=email, zweiter_faktor=True,
                    )
                if not (sich.totp_pruefen(person["totp_geheim"], code)
                        or sich.code_einloesen(person["id"], code)):
                    sich.versuch_merken("zweiter:" + email, "zweiter_faktor", False)
                    return self.show_admin_login(
                        "Der Code stimmt nicht.", email=email, zweiter_faktor=True,
                    )
                sich.versuch_merken("zweiter:" + email, "zweiter_faktor", True)
                if self.form_value(form, "geraet_vertrauen") == "1":
                    geraet_id = sich.geraet_anlegen(
                        browser[:60] or "Gerät", art="vertrauenswuerdig",
                        benutzer_id=person["id"], browser=browser,
                        vertrauen_tage=sich.GERAET_VERTRAUEN_TAGE,
                    )
            unternehmen = (person["rollen"][0]["unternehmen_id"]
                           if person["rollen"] else mand.STAMM_UNTERNEHMEN)
            sitzungs_id = sich.sitzung_anlegen(
                "admin", benutzer_id=person["id"], unternehmen_id=unternehmen,
                geraet_id=geraet_id or "", browser=browser,
                zweiter_faktor=bool(person["totp_aktiv"]),
            )
            sich.protokollieren(person["email"], "anmeldung", person["email"],
                                "Verwaltung angemeldet", quelle="konto",
                                unternehmen_id=unternehmen)
            self.send_response(303)
            self.setze_sitzungs_cookie("admin", sitzungs_id)
            if geraet_id:
                self.send_header(
                    "Set-Cookie",
                    f"geraet={geraet_id}; HttpOnly; SameSite=Lax; Path=/; Max-Age=2592000"
                    + ("; Secure" if self.sicher() else ""),
                )
            weiter = self.ap12_weiter_ziel()
            if weiter:
                self.send_header("Set-Cookie", "op_weiter=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0")
            self.send_header("Location", weiter or "/admin")
            self.end_headers()
            return

        if not notzugang_eingerichtet():
            return self.show_admin_login(notzugang_hinweis() or (
                "Es ist kein Notfallzugang eingerichtet. Bitte mit dem "
                "persönlichen Konto anmelden."))
        warten = sich.gebremst("admin-pin")
        if warten:
            return self.show_admin_login(
                f"Zu viele Fehlversuche. Bitte {warten} Sekunden warten."
            )
        settings = load_settings()
        if not verify_pin(pin, settings.get("admin_pin_hash")):
            sich.versuch_merken("admin-pin", "admin-pin", False)
            return self.show_admin_login("Falsche PIN.")
        sich.versuch_merken("admin-pin", "admin-pin", True)
        if verify_pin.veraltet:
            settings["admin_pin_hash"] = hash_pin(pin)
            save_settings(settings)
        sitzungs_id = sich.sitzung_anlegen(
            "admin", unternehmen_id=mand.STAMM_UNTERNEHMEN, browser=browser,
        )
        sich.protokollieren("Notfallzugang", "sicherheit", "notzugang",
                            "Notfallzugang benutzt",
                            nachher="Rechte: " + ", ".join(sorted(NOTZUGANG_RECHTE)),
                            quelle="notzugang-pin",
                            unternehmen_id=mand.STAMM_UNTERNEHMEN)
        self.send_response(303)
        self.setze_sitzungs_cookie("admin", sitzungs_id)
        self.send_header("Location", "/admin")
        self.end_headers()

    def handle_add_product(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        try:
            bulk_count = int(self.form_value(form, "bulk_add_count", "0") or "0")
        except ValueError:
            bulk_count = 0
        if bulk_count > 0:
            prepared = []
            for index in range(bulk_count):
                name = self.form_value(form, f"bulk_name_{index}").strip()
                category_value = self.form_value(form, f"bulk_category_{index}").strip() or "Allgemein"
                package_size = self.form_value(form, f"bulk_package_size_{index}").strip()
                source = self.form_value(form, f"bulk_source_{index}").strip()
                if not any([name, category_value and category_value != "Allgemein", package_size, source]):
                    continue
                if not (name and package_size and source):
                    continue
                categories = ensure_categories(split_categories(category_value))
                prepared.append((name, category_text(categories), package_size, source))
            if not prepared:
                return self.redirect("/admin/products?error=" + quote_plus("Bitte mindestens eine vollständige Produktzeile ausfüllen."))
            visible_to_text = ALL_LOCATIONS_KEY
            con = db()
            now = datetime.now().isoformat(timespec="seconds")
            for name, category, package_size, source in prepared:
                menge, einheit = gebinde_aus_text(package_size)
                con.execute(
                    """
                    INSERT INTO products (name, package_size, category, source, visible_to, image_filename, created_at,
                                          inhalt_menge, inhalt_einheit, artikelnummer, unternehmen_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (name, package_size, category, source, visible_to_text, None, now, menge, einheit, hausnummer_erzeugen(con),
                     unternehmen_jetzt()),
                )
            con.commit()
            con.close()
            return self.redirect("/admin/products?msg=" + quote_plus(f"{len(prepared)} Produkt(e) angelegt."))
        name = self.form_value(form, "name").strip()
        categories = ensure_categories(form_categories(form, "category"))
        category = category_text(categories)
        package_size = self.form_value(form, "package_size").strip()
        source = self.form_value(form, "source").strip()
        visible_to = [location["id"] for location in get_locations() if self.form_value(form, f"visible_{location['id']}")]
        if not visible_to:
            visible_to = location_ids()
        visible_to_text = ALL_LOCATIONS_KEY if set(visible_to) == set(location_ids()) else ",".join(visible_to)
        image_filename = None
        if "image" in form and isinstance(form["image"], UploadedFile):
            item = form["image"]
            if item.filename and item.content:
                if len(item.content) > MAX_IMAGE_BYTES:
                    return self.redirect("/admin/products?error=" + quote_plus("Das Produktbild ist zu groß. Bitte maximal 6 MB hochladen."))
                image_filename = slug_filename(item.filename)
                with open(os.path.join(UPLOAD_DIR, image_filename), "wb") as f:
                    f.write(item.content)
        if name and package_size and source and categories:
            preis_roh = self.form_value(form, "einkaufspreis").strip()
            einkaufspreis = parse_decimal(preis_roh, 0) or None if preis_roh else None
            inhalt_menge = parse_decimal(self.form_value(form, "inhalt_menge"), 0) or None
            inhalt_einheit = self.form_value(form, "inhalt_einheit").strip() or None
            if inhalt_menge is None:
                inhalt_menge, inhalt_einheit = gebinde_aus_text(package_size)
            if not self.darf("einkaufspreise.sehen"):
                einkaufspreis = None   # ohne Berechtigung werden Preisfelder nicht angenommen
            con = db()
            doppelt = stam.dublette_von(con, unternehmen_jetzt(), name, package_size)
            if doppelt:
                con.close()
                return self.redirect("/admin/products?error=" + quote_plus(
                    f"„{doppelt['name']}“ mit diesem Gebinde gibt es schon (Nr. {doppelt['id']}). Ein Artikel wird nur einmal angelegt."))
            con.execute(
                """
                INSERT INTO products (name, package_size, category, source, visible_to, image_filename, created_at,
                                      einkaufspreis, inhalt_menge, inhalt_einheit, preis_stand, artikelnummer, unternehmen_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name, package_size, category, source, visible_to_text, image_filename, datetime.now().isoformat(timespec="seconds"),
                 einkaufspreis, inhalt_menge, inhalt_einheit or "kg",
                 berlin_now().date().isoformat() if einkaufspreis is not None else None, hausnummer_erzeugen(con),
                 unternehmen_jetzt()),
            )
            neue_id = con.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
            if einkaufspreis is not None:
                try:
                    haendlerpreis_setzen(con, neue_id, source, None, einkaufspreis, inhalt_menge, inhalt_einheit or "kg",
                                         benutzer=self.ap02_wer(), herkunft="artikel_neu")
                except ValueError as fehler:
                    con.rollback()
                    con.close()
                    return self.redirect("/admin/products?error=" + quote_plus(str(fehler)))
            else:
                stam.bezugszeile_speichern(con, unternehmen_jetzt(), neue_id, source, benutzer=self.ap02_wer(),
                                           herkunft="artikel_neu", inhalt_menge=inhalt_menge,
                                           inhalt_einheit=inhalt_einheit or "kg")
            con.commit()
            con.close()
            self.redirect("/admin/products?msg=" + quote_plus("Produkt gespeichert."))
        else:
            self.redirect("/admin/products?error=" + quote_plus("Bitte Produktname, mindestens eine Kategorie, Gebindegröße und Bezugsquelle ausfüllen."))

    def handle_delete_product(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        pid = self.form_value(form, "id")
        con = db()
        if str(pid).isdigit() and stam.wird_verwendet(con, unternehmen_jetzt(), int(pid)):
            # AP04: Was in Bestellungen, Rezepten oder Inventuren vorkommt, wird nie gelöscht – nur deaktiviert.
            con.execute("UPDATE products SET active=0 WHERE id=? AND unternehmen_id=?", (pid, unternehmen_jetzt()))
            con.commit()
            con.close()
            return self.redirect("/admin/products?msg=" + quote_plus(
                "Der Artikel wird in Bestellungen, Rezepten oder Inventuren verwendet. Er wurde deshalb nicht gelöscht, sondern deaktiviert."))
        con.execute(
            "UPDATE products SET active=0, visible_to=?, deleted_at=? WHERE id=? AND unternehmen_id=? AND deleted_at IS NULL",
            (NO_LOCATIONS_KEY, berlin_now().isoformat(timespec="seconds"), pid, unternehmen_jetzt()),
        )
        con.commit()
        changed = con.total_changes
        con.close()
        if changed:
            self.redirect("/admin/products?msg=" + quote_plus("Produkt gelöscht. Bereits gespeicherte Bestellungen behalten ihre Produktdaten."))
        else:
            self.redirect("/admin/products?error=" + quote_plus("Produkt wurde nicht gefunden oder war bereits gelöscht."))

    def handle_update_product(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        product_id = self.form_value(form, "id").strip()
        product = get_product(product_id)
        if not product:
            return self.redirect("/admin/products?error=" + quote_plus("Produkt wurde nicht gefunden."))
        name = self.form_value(form, "name").strip()
        categories = ensure_categories(form_categories(form, "category", product_categories(product)))
        category = category_text(categories)
        package_size = self.form_value(form, "package_size").strip()
        source = self.form_value(form, "source").strip()
        active = 1 if self.form_value(form, "active", "1") == "1" else 0
        visible_to = [location["id"] for location in get_locations() if self.form_value(form, f"visible_{location['id']}")]
        if not visible_to:
            visible_to = location_ids()
        visible_to_text = ALL_LOCATIONS_KEY if set(visible_to) == set(location_ids()) else ",".join(visible_to)
        if not (name and package_size and source and categories):
            return self.redirect(f"/admin/edit-product?id={quote_plus(product_id)}&error=" + quote_plus("Bitte Produktname, mindestens eine Kategorie, Gebindegröße und Bezugsquelle ausfüllen."))
        image_filename = product["image_filename"]
        if "image" in form and isinstance(form["image"], UploadedFile):
            item = form["image"]
            if item.filename and item.content:
                if len(item.content) > MAX_IMAGE_BYTES:
                    return self.redirect(f"/admin/edit-product?id={quote_plus(product_id)}&error=" + quote_plus("Das Produktbild ist zu groß. Bitte maximal 6 MB hochladen."))
                image_filename = slug_filename(item.filename)
                with open(os.path.join(UPLOAD_DIR, image_filename), "wb") as f:
                    f.write(item.content)
        preis_roh = self.form_value(form, "einkaufspreis").strip()
        einkaufspreis = parse_decimal(preis_roh, 0) or None if preis_roh else None
        inhalt_menge = parse_decimal(self.form_value(form, "inhalt_menge"), 0) or product["inhalt_menge"]
        inhalt_einheit = self.form_value(form, "inhalt_einheit").strip() or product["inhalt_einheit"] or "kg"
        con = db()
        doppelt = stam.dublette_von(con, unternehmen_jetzt(), name, package_size, ausser_id=product["id"])
        if doppelt:
            con.close()
            return self.redirect(f"/admin/edit-product?id={quote_plus(product_id)}&error=" + quote_plus(
                f"„{doppelt['name']}“ mit diesem Gebinde gibt es schon (Nr. {doppelt['id']}). Ein Artikel wird nur einmal angelegt."))
        # Preisfelder nur mit Berechtigung; ohne sie bleibt der Preis unverändert
        if self.darf("einkaufspreise.sehen") and (einkaufspreis is not None or inhalt_menge):
            try:
                haendlerpreis_setzen(con, product["id"], source or product["source"], None,
                                     einkaufspreis, inhalt_menge, inhalt_einheit,
                                     benutzer=self.ap02_wer(), herkunft="manuell")
            except ValueError as fehler:
                con.rollback()
                con.close()
                return self.redirect(f"/admin/edit-product?id={quote_plus(product_id)}&error=" + quote_plus(str(fehler)))
        con.execute(
            """
            UPDATE products
            SET name=?, category=?, package_size=?, source=?, visible_to=?, image_filename=?, active=?
            WHERE id=? AND unternehmen_id=?
            """,
            (name, category, package_size, source, visible_to_text, image_filename, active, product_id, unternehmen_jetzt()),
        )
        con.commit()
        con.close()
        self.redirect("/admin/products?msg=" + quote_plus("Produktänderungen gespeichert."))

    def handle_bulk_products(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        product_ids = [key.replace("selected_", "", 1) for key, value in form.items() if key.startswith("selected_") and value]
        product_ids = [pid for pid in product_ids if str(pid).isdigit()]
        if not product_ids:
            return self.redirect("/admin/products?error=" + quote_plus("Bitte zuerst mindestens ein Produkt auswählen."))

        placeholders = ",".join("?" for _ in product_ids)
        action = self.form_value(form, "bulk_action", "update")
        con = db()
        try:
            if action == "delete":
                # AP04: verwendete Artikel werden nur deaktiviert, nie gelöscht
                benutzt = [pid for pid in product_ids if stam.wird_verwendet(con, unternehmen_jetzt(), int(pid))]
                frei = [pid for pid in product_ids if pid not in benutzt]
                if benutzt:
                    con.execute(f"UPDATE products SET active=0 WHERE id IN ({','.join('?' for _ in benutzt)}) AND unternehmen_id=?",
                                [*benutzt, unternehmen_jetzt()])
                if frei:
                    con.execute(
                        f"UPDATE products SET active=0, visible_to=?, deleted_at=? WHERE id IN ({','.join('?' for _ in frei)}) AND unternehmen_id=? AND deleted_at IS NULL",
                        [NO_LOCATIONS_KEY, berlin_now().isoformat(timespec="seconds"), *frei, unternehmen_jetzt()],
                    )
                con.commit()
                if benutzt:
                    return self.redirect("/admin/products?msg=" + quote_plus(
                        f"{len(frei)} Produkt(e) gelöscht, {len(benutzt)} verwendete Artikel nur deaktiviert (sie kommen in Bestellungen, Rezepten oder Inventuren vor)."))
                return self.redirect("/admin/products?msg=" + quote_plus(f"{len(frei)} Produkt(e) gelöscht. Bereits gespeicherte Bestellungen behalten ihre Produktdaten."))

            updates = []
            params = []
            bulk_categories = [category for category in get_category_names(True) if self.form_value(form, category_input_name("bulk_category", category))]
            bulk_source = self.form_value(form, "bulk_source").strip()
            bulk_active = self.form_value(form, "bulk_active", "keep")
            visibility_mode = self.form_value(form, "bulk_visibility_mode", "keep")

            if bulk_categories:
                updates.append("category=?")
                params.append(category_text(ensure_categories(bulk_categories)))
            if bulk_source:
                updates.append("source=?")
                params.append(bulk_source)
            if bulk_active in ["0", "1"]:
                updates.append("active=?")
                params.append(1 if bulk_active == "1" else 0)
            if visibility_mode == "all":
                updates.append("visible_to=?")
                params.append(ALL_LOCATIONS_KEY)
            elif visibility_mode == "custom":
                visible_to = [location["id"] for location in get_locations() if self.form_value(form, f"bulk_visible_{location['id']}")]
                if not visible_to:
                    con.close()
                    return self.redirect("/admin/products?error=" + quote_plus("Bitte für die neue Sichtbarkeit mindestens einen Standort auswählen."))
                visible_to_text = ALL_LOCATIONS_KEY if set(visible_to) == set(location_ids()) else ",".join(visible_to)
                updates.append("visible_to=?")
                params.append(visible_to_text)

            if not updates:
                con.close()
                return self.redirect("/admin/products?error=" + quote_plus("Bitte mindestens eine Änderung für die ausgewählten Produkte auswählen."))

            params.extend(product_ids)
            params.append(unternehmen_jetzt())
            con.execute(f"UPDATE products SET {', '.join(updates)} WHERE id IN ({placeholders}) AND deleted_at IS NULL AND unternehmen_id=?", params)
            con.commit()
            return self.redirect("/admin/products?msg=" + quote_plus(f"{len(product_ids)} Produkt(e) aktualisiert."))
        finally:
            con.close()

    def handle_combined_order_pdf(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        return_location = self.form_value(form, "return_location").strip()
        return_day = self.form_value(form, "return_day").strip()
        order_ids = [key.replace("order_", "", 1) for key, value in form.items() if key.startswith("order_") and value]
        if self.form_value(form, "alle_offenen") == "1":
            con = db()
            order_ids = bw.offene_ids(con, unternehmen_jetzt(), self.form_value(form, "standort").strip())
            con.close()
        orders = get_orders_by_ids(order_ids)
        if len(orders) < 1:
            return self.redirect(admin_orders_return_url(error="Bitte mindestens eine Bestellung auswählen.", open_location=return_location, open_day=return_day))
        try:
            pdf_filename = create_combined_order_pdf(orders)
            with open(os.path.join(ORDER_DIR, pdf_filename), "rb") as f:
                store_pdf_file(pdf_filename, f.read())
        except Exception as exc:
            print(f"Gesamtbestellung-PDF fehlgeschlagen: {exc}")
            return self.redirect(admin_orders_return_url(error="Die Gesamtbestellung konnte nicht als PDF erstellt werden.", open_location=return_location, open_day=return_day))
        return self.redirect(admin_orders_return_url(message=f"Gesamtbestellung aus {len(orders)} Bestellung(en) wurde erstellt.", pdf=pdf_filename, open_location=return_location, open_day=return_day))

    def handle_delete_orders(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        return_to = self.form_value(form, "return_to", "/admin/orders").strip()
        return_location = self.form_value(form, "return_location").strip()
        return_day = self.form_value(form, "return_day").strip()
        if return_to not in ["/admin", "/admin/orders"]:
            return_to = "/admin/orders"
        order_ids = [key.replace("order_", "", 1) for key, value in form.items() if key.startswith("order_") and value]
        if not order_ids:
            if return_to == "/admin/orders":
                return self.redirect(admin_orders_return_url(error="Bitte zuerst mindestens eine Bestellung auswählen.", open_location=return_location, open_day=return_day))
            return self.redirect(return_to + "?error=" + quote_plus("Bitte zuerst mindestens eine Bestellung auswählen."))
        deleted_count = delete_orders_by_ids(order_ids)
        if not deleted_count:
            if return_to == "/admin/orders":
                return self.redirect(admin_orders_return_url(error="Die ausgewählte Bestellung wurde nicht gefunden.", open_location=return_location, open_day=return_day))
            return self.redirect(return_to + "?error=" + quote_plus("Die ausgewählte Bestellung wurde nicht gefunden."))
        if return_to == "/admin/orders":
            return self.redirect(admin_orders_return_url(message=f"{deleted_count} Bestellung(en) gelöscht.", open_location=return_location))
        return self.redirect(return_to + "?msg=" + quote_plus(f"{deleted_count} Bestellung(en) gelöscht."))

    def handle_order_status(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        return_location = self.form_value(form, "return_location").strip()
        return_day = self.form_value(form, "return_day").strip()
        order_ids = [key.replace("order_", "", 1) for key, value in form.items() if key.startswith("order_") and value]
        if not order_ids:
            return self.redirect(admin_orders_return_url(error="Bitte zuerst mindestens eine Bestellung auswählen.", open_location=return_location, open_day=return_day))
        completed = self.form_value(form, "completed", "1") == "1"
        changed = set_orders_completed(order_ids, completed=completed)
        if not changed:
            return self.redirect(admin_orders_return_url(error="Die ausgewählte Bestellung wurde nicht gefunden.", open_location=return_location, open_day=return_day))
        message = "Bestellung als erledigt markiert." if completed else "Bestellung wieder geöffnet."
        return self.redirect(admin_orders_return_url(message=message, open_location=return_location, open_day=return_day))

    def handle_order_item_status(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        return_order = self.form_value(form, "return_order").strip()
        return_location = self.form_value(form, "return_location").strip()
        return_target = "/admin/orders"
        if return_location:
            return_target += "?ansicht=" + quote_plus(return_location) if return_location in ("offen", "erledigt") else "?open_location=" + quote_plus(return_location)
        if return_order.isdigit():
            return_target += "#order-" + return_order
        item_ids = [key.replace("item_", "", 1) for key, value in form.items() if key.startswith("item_") and value]
        if not item_ids:
            return self.redirect("/admin/orders?error=" + quote_plus("Bitte zuerst mindestens eine Position auswählen."))
        completed = self.form_value(form, "completed", "1") == "1"
        changed = set_order_items_completed(item_ids, completed=completed)
        if not changed:
            return self.redirect("/admin/orders?error=" + quote_plus("Die ausgewählte Position wurde nicht gefunden."))
        bestellungen_automatisch_erledigen()
        return self.redirect(return_target)

    def handle_delete_order_items(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        return_order = self.form_value(form, "return_order").strip()
        return_location = self.form_value(form, "return_location").strip()
        return_target = "/admin/orders"
        if return_location:
            return_target += "?ansicht=" + quote_plus(return_location) if return_location in ("offen", "erledigt") else "?open_location=" + quote_plus(return_location)
        if return_order.isdigit():
            return_target += "#order-" + return_order
        item_ids = [key.replace("item_", "", 1) for key, value in form.items() if key.startswith("item_") and value]
        if not item_ids:
            return self.redirect("/admin/orders?error=" + quote_plus("Bitte zuerst mindestens eine Position auswählen."))
        changed = delete_order_items_by_ids(item_ids)
        if not changed:
            return self.redirect("/admin/orders?error=" + quote_plus("Die ausgewählte Position wurde nicht gefunden."))
        return self.redirect(return_target)

    def handle_delete_category(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        name = self.form_value(form, "name").strip()
        if name and category_key(name) != category_key("Allgemein"):
            con = db()
            product_rows = con.execute("SELECT category FROM products WHERE deleted_at IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
            product_count = sum(1 for row in product_rows if product_has_category(row["category"], name))
            if product_count:
                con.close()
                return self.redirect("/admin/categories?error=" + quote_plus("Kategorie kann nicht gelöscht werden, solange noch Produkte zugeordnet sind. Bitte Produkte vorher bearbeiten."))
            cur = con.execute(
                "UPDATE categories SET active=0, deleted_at=? WHERE category_key=? AND deleted_at IS NULL",
                (berlin_now().isoformat(timespec="seconds"), category_key(name)),
            )
            con.commit()
            deleted = cur.rowcount
            con.close()
            if not deleted:
                return self.redirect("/admin/categories?error=" + quote_plus("Kategorie wurde nicht gefunden oder war bereits gelöscht."))
        self.redirect("/admin/categories?msg=" + quote_plus("Kategorie gelöscht."))

    def handle_settings(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        settings = load_settings()
        if self.form_value(form, "change_admin_pin"):
            current_pin = self.form_value(form, "current_admin_pin").strip()
            new_pin = self.form_value(form, "new_admin_pin").strip()
            confirm_pin = self.form_value(form, "new_admin_pin_confirm").strip()
            if not verify_pin(current_pin, settings.get("admin_pin_hash")):
                return self.redirect("/admin/settings?error=" + quote_plus("Die aktuelle Admin-PIN ist falsch."))
            if len(new_pin) < 4:
                return self.redirect("/admin/settings?error=" + quote_plus("Die neue Admin-PIN muss mindestens 4 Zeichen haben."))
            if new_pin != confirm_pin:
                return self.redirect("/admin/settings?error=" + quote_plus("Die neue Admin-PIN und die Wiederholung stimmen nicht überein."))
            settings["admin_pin_hash"] = hash_pin(new_pin)
            save_settings(settings)
            return self.redirect("/admin/settings?msg=" + quote_plus("Admin-PIN gespeichert. Bitte beim nächsten Login die neue PIN verwenden."))
        if "order_email_to" in form:          # die Adressen stehen seit „Mailkonten“ dort; ältere Formulare bleiben gültig
            settings["order_email_to"] = self.form_value(form, "order_email_to").strip()
        settings["whatsapp_number"] = self.form_value(form, "whatsapp_number").strip()
        if "time_export_email" in form:
            settings["time_export_email"] = self.form_value(form, "time_export_email").strip() or "info@opapeters.de"
        save_settings(settings)
        self.redirect("/admin/settings?msg=" + quote_plus("Einstellungen gespeichert."))

    def handle_employees(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        try:
            count = int(self.form_value(form, "employee_count", "0") or "0")
        except ValueError:
            count = 0
        employees = []
        for index in range(count):
            status = self.form_value(form, f"employee_status_{index}").strip()
            if self.form_value(form, f"employee_remove_{index}") or status == "loeschen":
                continue
            name = self.form_value(form, f"employee_name_{index}").strip()
            if not name:
                continue
            employees.append({
                "id": self.form_value(form, f"employee_id_{index}").strip(),
                "name": name,
                "active": (status == "aktiv") if status else bool(self.form_value(form, f"employee_active_{index}")),
                "hourly_wage": parse_decimal(self.form_value(form, f"employee_hourly_wage_{index}")),
                "monthly_hours": parse_decimal(self.form_value(form, f"employee_monthly_hours_{index}")),
            })
        new_name = self.form_value(form, "new_employee_name").strip()
        if new_name:
            employees.append({
                "name": new_name,
                "active": True,
                "hourly_wage": parse_decimal(self.form_value(form, "new_employee_hourly_wage")),
                "monthly_hours": parse_decimal(self.form_value(form, "new_employee_monthly_hours")),
            })
        vorher_liste = get_time_employees(active_only=False)
        employees = normalize_time_employees(employees)
        save_time_employees(employees)
        mit.umbenennungen_nachziehen(DB_PATH, vorher_liste, employees, wer=self.ap02_wer())
        active_count = sum(1 for employee in employees if employee.get("active"))
        self.redirect("/admin/employees?msg=" + quote_plus(f"Personen gespeichert. {active_count} aktive Person(en) verfügbar."))


    def collect_min_stock_items(self, form, prefix):
        try:
            count = int(self.form_value(form, f"{prefix}_count", "0") or "0")
        except ValueError:
            count = 0
        items = []
        for row_index in range(count):
            product_id = self.form_value(form, f"{prefix}_product_{row_index}").strip()
            quantity = self.form_value(form, f"{prefix}_qty_{row_index}").strip()
            if not product_id and not quantity:
                continue
            items.append({"product_id": product_id, "quantity": quantity})
        return normalize_min_stock_items(items)

    def collect_cockpit_tasks(self, form, prefix):
        try:
            count = int(self.form_value(form, f"{prefix}_task_count", "0") or "0")
        except ValueError:
            count = 0
        items = []
        for row_index in range(count):
            title = self.form_value(form, f"{prefix}_task_title_{row_index}").strip()
            if not title:
                continue
            items.append({
                "id": self.form_value(form, f"{prefix}_task_id_{row_index}").strip(),
                "title": title,
                "template": bool(self.form_value(form, f"{prefix}_task_template_{row_index}")),
                "active": bool(self.form_value(form, f"{prefix}_task_active_{row_index}")),
                "image_filename": self.save_cockpit_image_upload(
                    form,
                    f"{prefix}_task_image_{row_index}",
                    self.form_value(form, f"{prefix}_task_image_current_{row_index}").strip(),
                ),
            })
        return normalize_cockpit_tasks(items)

    def collect_cockpit_orders(self, form, prefix):
        try:
            count = int(self.form_value(form, f"{prefix}_order_count", "0") or "0")
        except ValueError:
            count = 0
        items = []
        for row_index in range(count):
            title = self.form_value(form, f"{prefix}_order_title_{row_index}").strip()
            note = self.form_value(form, f"{prefix}_order_note_{row_index}").strip()
            if not title and not note:
                continue
            items.append({
                "id": self.form_value(form, f"{prefix}_order_id_{row_index}").strip(),
                "title": title,
                "note": note,
                "active": bool(self.form_value(form, f"{prefix}_order_active_{row_index}")),
                "image_filename": self.save_cockpit_image_upload(
                    form,
                    f"{prefix}_order_image_{row_index}",
                    self.form_value(form, f"{prefix}_order_image_current_{row_index}").strip(),
                ),
            })
        return normalize_cockpit_orders(items)

    def collect_cockpit_infos(self, form, prefix):
        try:
            count = int(self.form_value(form, f"{prefix}_info_count", "0") or "0")
        except ValueError:
            count = 0
        items = []
        for row_index in range(count):
            title = self.form_value(form, f"{prefix}_info_title_{row_index}").strip()
            text = self.form_value(form, f"{prefix}_info_text_{row_index}").strip()
            if not title and not text:
                continue
            items.append({
                "id": self.form_value(form, f"{prefix}_info_id_{row_index}").strip(),
                "title": title,
                "text": text,
                "active": bool(self.form_value(form, f"{prefix}_info_active_{row_index}")),
                "image_filename": self.save_cockpit_image_upload(
                    form,
                    f"{prefix}_info_image_{row_index}",
                    self.form_value(form, f"{prefix}_info_image_current_{row_index}").strip(),
                ),
            })
        return normalize_cockpit_infos(items)


    def save_cockpit_image_upload(self, form, field_name, current_filename=""):
        current_filename = os.path.basename(str(current_filename or "").strip())
        uploaded = form.get(field_name)
        if not isinstance(uploaded, UploadedFile) or not uploaded.filename or not uploaded.content:
            return current_filename
        if len(uploaded.content) > MAX_IMAGE_BYTES:
            raise RequestTooLarge("Das Bild ist zu groß. Bitte maximal 6 MB hochladen.")
        image_filename = slug_filename(uploaded.filename)
        with open(os.path.join(UPLOAD_DIR, image_filename), "wb") as f:
            f.write(uploaded.content)
        return image_filename


    def collect_production_jobs(self, form, prefix):
        try:
            count = int(self.form_value(form, f"{prefix}_production_count", "0") or "0")
        except ValueError:
            count = 0
        items = []
        for row_index in range(count):
            customer_name = self.form_value(form, f"{prefix}_production_customer_name_{row_index}").strip()
            legacy_title = self.form_value(form, f"{prefix}_production_title_{row_index}").strip()
            order_text = self.form_value(form, f"{prefix}_production_order_text_{row_index}").strip()
            due_date = self.form_value(form, f"{prefix}_production_due_date_{row_index}").strip()
            section = self.form_value(form, f"{prefix}_production_section_{row_index}").strip()
            note = self.form_value(form, f"{prefix}_production_note_{row_index}").strip()
            if not customer_name and not legacy_title and not order_text and not due_date and not note:
                continue
            items.append({
                "id": self.form_value(form, f"{prefix}_production_id_{row_index}").strip(),
                "section": section,
                "title": customer_name or legacy_title or order_text,
                "customer_name": customer_name or legacy_title,
                "order_text": order_text,
                "due_date": due_date,
                "note": note,
                "active": bool(self.form_value(form, f"{prefix}_production_active_{row_index}")),
                "source": "admin",
                "image_filename": self.save_cockpit_image_upload(
                    form,
                    f"{prefix}_production_image_{row_index}",
                    self.form_value(form, f"{prefix}_production_image_current_{row_index}").strip(),
                ),
            })
        return normalize_production_jobs(items)


    def handle_admin_cockpit_content(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        requested_open_location = self.form_value(form, "open_location").strip()
        try:
            location_count = int(self.form_value(form, "location_count", "0") or "0")
        except ValueError:
            location_count = 0
        existing_locations = get_locations()
        locations_by_id = {location["id"]: location for location in existing_locations}
        updated_locations = []
        for index in range(location_count):
            location_id = self.form_value(form, f"location_id_{index}").strip()
            location = locations_by_id.get(location_id)
            if not location:
                continue
            prefix = f"cockpit_content_{index}"
            updated = dict(location)
            updated["cockpit_tasks"] = self.collect_cockpit_tasks(form, prefix)
            updated["cockpit_orders"] = self.collect_cockpit_orders(form, prefix)
            updated["cockpit_infos"] = self.collect_cockpit_infos(form, prefix)
            updated["production_jobs"] = self.collect_production_jobs(form, prefix)
            updated_locations.append(updated)
        updated_by_id = {location["id"]: location for location in updated_locations}
        final_locations = [updated_by_id.get(location["id"], location) for location in existing_locations]
        save_locations(normalize_locations(final_locations))
        valid_location_ids = {location["id"] for location in final_locations}
        target = "/admin/cockpit-content?msg=" + quote_plus("Aufträge und Aufgaben gespeichert.")
        if requested_open_location in valid_location_ids:
            target += "&location=" + quote_plus(requested_open_location)
            target += "#cockpit-content-" + quote_plus(requested_open_location)
        self.redirect(target)


    def handle_locations(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        requested_open_location = self.form_value(form, "open_location").strip()
        try:
            location_count = int(self.form_value(form, "location_count", "0") or "0")
        except ValueError:
            location_count = 0
        locations = []
        existing_locations_by_id = {location["id"]: location for location in get_locations()}
        existing_category_updates = {}
        categories = get_category_names(True)
        for index in range(location_count):
            if self.form_value(form, f"location_remove_{index}"):
                continue
            name = self.form_value(form, f"location_name_{index}").strip()
            if not name:
                continue
            location_id = self.form_value(form, f"location_id_{index}").strip() or make_location_id(name)
            existing_location = existing_locations_by_id.get(location_id, {})
            locations.append(
                {
                    "id": location_id,
                    "name": name,
                    "role": self.form_value(form, f"location_role_{index}", "standard").strip(),
                    "contact_name": self.form_value(form, f"location_contact_name_{index}").strip(),
                    "password": standort_passwort_uebernehmen(
                        self.form_value(form, f"location_password_{index}"),
                        existing_location.get("password"),
                    ),
                    "time_tracking_enabled": bool(self.form_value(form, f"location_time_tracking_{index}")),
                    "time_tracking_max_end": self.form_value(form, f"location_time_tracking_max_end_{index}").strip(),
                    "min_stock_enabled": bool(self.form_value(form, f"location_min_stock_enabled_{index}")),
                    "min_stock_items": self.collect_min_stock_items(form, f"location_min_stock_{index}"),
                    "cockpit_tasks": existing_location.get("cockpit_tasks", []),
                    "cockpit_orders": existing_location.get("cockpit_orders", []),
                    "cockpit_infos": existing_location.get("cockpit_infos", []),
                    "production_jobs": existing_location.get("production_jobs", []),
                }
            )
            existing_category_updates[location_id] = [
                category for category in categories
                if self.form_value(form, f"location_category_{index}_{category}")
            ]
        new_name = self.form_value(form, "new_location_name").strip()
        new_location_categories = [
            category for category in categories
            if self.form_value(form, f"new_location_category_{category}")
        ]
        if new_name:
            locations.append(
                {
                    "id": make_location_id(new_name),
                    "name": new_name,
                    "role": self.form_value(form, "new_location_role", "standard").strip(),
                    "contact_name": self.form_value(form, "new_location_contact_name").strip(),
                    "password": standort_passwort_uebernehmen(
                        self.form_value(form, "new_location_password")
                    ),
                    "time_tracking_enabled": bool(self.form_value(form, "new_location_time_tracking")),
                    "time_tracking_max_end": self.form_value(form, "new_location_time_tracking_max_end").strip(),
                    "min_stock_enabled": bool(self.form_value(form, "new_location_min_stock_enabled")),
                    "min_stock_items": self.collect_min_stock_items(form, "new_location_min_stock"),
                    "cockpit_tasks": [],
                    "cockpit_orders": [],
                    "cockpit_infos": [],
                    "production_jobs": [],
                }
            )
        if not locations:
            return self.redirect("/admin/locations?msg=" + quote_plus("Bitte mindestens einen Standort anlegen."))
        normalized_locations = normalize_locations(locations)
        new_location_id = normalized_locations[-1]["id"] if new_name and normalized_locations else ""
        save_locations(normalized_locations)
        valid_location_ids = {location["id"] for location in normalized_locations}
        if requested_open_location not in valid_location_ids:
            requested_open_location = new_location_id if new_location_id else ""
        for location_id, selected_categories in existing_category_updates.items():
            if location_id in valid_location_ids:
                apply_category_visibility_for_location(location_id, selected_categories)
        if new_location_id:
            apply_category_visibility_for_location(new_location_id, new_location_categories)
        target = "/admin/locations?msg=" + quote_plus("Standorte gespeichert.")
        if requested_open_location:
            target += "&open_location=" + quote_plus(requested_open_location)
            target += "#location-" + quote_plus(requested_open_location)
        self.redirect(target)

    def handle_visibility(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        location_id = self.form_value(form, "location_id").strip()
        if not find_location(location_id):
            return self.redirect("/admin/visibility?error=" + quote_plus("Bitte einen gültigen Standort auswählen."))
        selected_products = {
            key.replace("product_", "", 1)
            for key, value in form.items()
            if key.startswith("product_") and value
        }
        selected_categories = {
            key.replace("category_", "", 1)
            for key, value in form.items()
            if key.startswith("category_") and value
        }
        con = db()
        rows = con.execute("SELECT id, category, visible_to FROM products WHERE deleted_at IS NULL AND unternehmen_id=?", (unternehmen_jetzt(),)).fetchall()
        updated = 0
        for row in rows:
            visible = product_visible_location_keys(row["visible_to"])
            should_show = str(row["id"]) in selected_products or any(category in selected_categories for category in product_categories(row))
            if should_show and location_id not in visible:
                visible.append(location_id)
                updated += 1
            elif not should_show and location_id in visible:
                visible = [key for key in visible if key != location_id]
                updated += 1
            con.execute("UPDATE products SET visible_to=? WHERE id=?", (store_visible_locations(visible), row["id"]))
        con.commit()
        con.close()
        text = f"Sortiment gespeichert. {updated} Änderung(en)."
        return self.redirect("/admin/location?id=" + quote_plus(location_id) + "&tab=sortiment&msg=" + quote_plus(text))

    def handle_time_entry(self):
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        location = find_location(buyer_key)
        if not location or not location_can_time(location):
            return self.redirect("/")
        form = self.read_form()
        employee_name = self.form_value(form, "employee_name").strip()
        work_location = self.form_value(form, "work_location").strip()
        start_time = self.form_value(form, "start_time").strip()
        end_time = self.form_value(form, "end_time").strip()
        note = self.form_value(form, "note").strip()
        allowed_employees = {normalize_text_key(name) for name in get_time_employee_names(True)}
        if not allowed_employees:
            return self.show_time_form("Bitte zuerst im Adminbereich Personen für die Zeiterfassung anlegen.")
        if normalize_text_key(employee_name) not in allowed_employees:
            return self.show_time_form("Bitte eine angelegte Person aus der Liste auswählen.")
        duration, error = validate_time_entry(location, employee_name, work_location, start_time, end_time, admin=False)
        if error:
            return self.show_time_form(error)
        if find_duplicate_time_entry(employee_name, today_iso(), start_time, end_time):
            return self.show_time_form("Schicht bereits registriert.")
        now = berlin_now().strftime("%d.%m.%Y %H:%M")
        con = db()
        con.execute(
            """
            INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, mitarbeiter_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (buyer_key, location["name"], employee_name, work_location, today_iso(), start_time, end_time, duration, note, now, mit.id_zu_name(employee_name)),
        )
        con.commit()
        con.close()
        send_time_entry_push(employee_name, work_location, today_iso(), start_time, end_time, duration, note, created_by_admin=False)
        order_back_button = '<a class="button primary" href="/">Zurück zum Bestellsystem</a>' if location_can_order(location) else ""
        body = f"""
        <section class="box narrow success">
            <h2>Zeiterfassung gespeichert</h2>
            <p>Deine Zeiterfassung wurde erfolgreich gespeichert.</p>
            <p>Wir wünschen dir einen schönen Feierabend.</p>
            <p>{esc(farewell_message())}</p>
            <p>{order_back_button} <a class="button" href="/time">Weitere Zeit erfassen</a></p>
        </section>
        """
        self.send_html(page("Zeiterfassung gespeichert", body, buyer_key=buyer_key))

    def handle_create_time_entry(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        location_id = self.form_value(form, "location_id").strip()
        location = find_location(location_id)
        if not location:
            return self.redirect("/admin/time?error=" + quote_plus("Bitte einen gültigen Standort auswählen."))
        employee_name = self.form_value(form, "employee_name").strip()
        active_employees = {normalize_text_key(name) for name in get_time_employee_names(active_only=True)}
        if not active_employees:
            return self.redirect("/admin/time?error=" + quote_plus("Bitte zuerst unter Personen mindestens eine aktive Person anlegen."))
        if normalize_text_key(employee_name) not in active_employees:
            return self.redirect("/admin/time?error=" + quote_plus("Bitte eine aktive Person aus der Liste auswählen."))
        try:
            shift_count = min(max(int(self.form_value(form, "shift_count", "0") or 0), 1), 50)
        except ValueError:
            shift_count = 0
        work_location = location["name"]
        shift_rows = []
        first_month = current_month()
        for index in range(shift_count):
            work_date = self.form_value(form, f"shift_date_{index}").strip()
            start_time = self.form_value(form, f"shift_start_{index}").strip()
            end_time = self.form_value(form, f"shift_end_{index}").strip()
            note = self.form_value(form, f"shift_note_{index}").strip()
            if not any([start_time, end_time, note]):
                continue
            row_number = index + 1
            if not work_date or not start_time or not end_time:
                return self.redirect("/admin/time?error=" + quote_plus(f"Zeile {row_number}: Bitte Datum, Anfang und Ende ausfüllen oder die Zeile leer lassen."))
            try:
                datetime.strptime(work_date, "%Y-%m-%d")
            except ValueError:
                return self.redirect("/admin/time?error=" + quote_plus(f"Zeile {row_number}: Bitte ein gültiges Datum verwenden."))
            if not is_valid_hhmm(start_time):
                return self.redirect(f"/admin/time?month={quote_plus(work_date[:7])}&error=" + quote_plus(f"Zeile {row_number}: Bitte die Anfangszeit in 15-Minuten-Schritten auswählen."))
            duration, error = validate_time_entry(location, employee_name, work_location, start_time, end_time, admin=True)
            first_month = work_date[:7] if not shift_rows else first_month
            if error:
                return self.redirect(f"/admin/time?month={quote_plus(work_date[:7])}&error=" + quote_plus(f"Zeile {row_number}: {error}"))
            for existing_date, existing_start, existing_end, _existing_duration, _existing_note in shift_rows:
                if existing_date == work_date:
                    existing_start_minutes = minutes_from_clock_time(existing_start)
                    existing_end_minutes = minutes_from_hhmm(existing_end)
                    start_minutes = minutes_from_clock_time(start_time)
                    end_minutes = minutes_from_hhmm(end_time)
                    if existing_start_minutes is not None and existing_end_minutes is not None and start_minutes is not None and end_minutes is not None:
                        if existing_start_minutes < end_minutes and start_minutes < existing_end_minutes:
                            return self.redirect(f"/admin/time?month={quote_plus(work_date[:7])}&error=" + quote_plus(f"Zeile {row_number}: Schicht bereits registriert."))
            if find_duplicate_time_entry(employee_name, work_date, start_time, end_time):
                return self.redirect(f"/admin/time?month={quote_plus(work_date[:7])}&error=" + quote_plus(f"Zeile {row_number}: Schicht bereits registriert."))
            shift_rows.append((work_date, start_time, end_time, duration, note))
        if not shift_rows:
            return self.redirect("/admin/time?error=" + quote_plus("Bitte mindestens eine Schicht vollständig ausfüllen."))
        now = berlin_now().strftime("%d.%m.%Y %H:%M")
        con = db()
        for work_date, start_time, end_time, duration, note in shift_rows:
            con.execute(
                """
                INSERT INTO time_entries (location_id, location_name, employee_name, work_location, work_date, start_time, end_time, duration_minutes, note, created_at, updated_at, edited, mitarbeiter_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (location_id, location["name"], employee_name, work_location, work_date, start_time, end_time, duration, note, now, now, mit.id_zu_name(employee_name)),
            )
        con.commit()
        con.close()
        for work_date, start_time, end_time, duration, note in shift_rows:
            send_time_entry_push(employee_name, work_location, work_date, start_time, end_time, duration, note, created_by_admin=True)
        message = "Eine Schicht wurde manuell nachgetragen." if len(shift_rows) == 1 else f"{len(shift_rows)} Schichten wurden manuell nachgetragen."
        self.redirect(f"/admin/time?month={quote_plus(first_month)}&msg=" + quote_plus(message))

    def handle_time_settings(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        month = self.form_value(form, "month", current_month()).strip()
        if not re.match(r"^\d{4}-\d{2}$", month):
            month = current_month()
        locations = get_locations()
        for location in locations:
            value = self.form_value(form, f"time_limit_{location['id']}").strip()
            if value and not is_valid_hhmm(value):
                return self.redirect(
                    f"/admin/time?month={quote_plus(month)}&error="
                    + quote_plus(f"Bitte für {location['name']} eine gültige Uhrzeit in 15-Minuten-Schritten auswählen.")
                )
            location["time_tracking_max_end"] = value
        save_locations(locations)
        return self.redirect(
            f"/admin/time?month={quote_plus(month)}&msg="
            + quote_plus("Die maximalen Endzeiten wurden gespeichert.")
        )

    def handle_update_time_entry(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        entry_id = self.form_value(form, "id").strip()
        entry = time_entry_by_id(entry_id)
        if not entry:
            return self.redirect("/admin/time?error=" + quote_plus("Zeiteintrag wurde nicht gefunden."))
        work_date = self.form_value(form, "work_date").strip()
        try:
            datetime.strptime(work_date, "%Y-%m-%d")
        except ValueError:
            return self.redirect("/admin/time?error=" + quote_plus("Bitte ein gültiges Datum verwenden."))
        employee_name = self.form_value(form, "employee_name").strip()
        work_location = self.form_value(form, "work_location").strip()
        start_time = self.form_value(form, "start_time").strip()
        end_time = self.form_value(form, "end_time").strip()
        note = self.form_value(form, "note").strip()
        duration, error = validate_time_entry(find_location(entry["location_id"]), employee_name, work_location, start_time, end_time, admin=True)
        month = work_date[:7]
        if error:
            return self.redirect(f"/admin/time?month={quote_plus(month)}&error=" + quote_plus(error))
        if find_duplicate_time_entry(employee_name, work_date, start_time, end_time, exclude_id=entry_id):
            return self.redirect(f"/admin/time?month={quote_plus(month)}&error=" + quote_plus("Schicht bereits registriert."))
        updated_at = berlin_now().strftime("%d.%m.%Y %H:%M")
        con = db()
        con.execute(
            """
            UPDATE time_entries
            SET employee_name=?, work_location=?, work_date=?, start_time=?, end_time=?, duration_minutes=?, note=?, updated_at=?, edited=1
            WHERE id=?
            """,
            (employee_name, work_location, work_date, start_time, end_time, duration, note, updated_at, entry_id),
        )
        con.commit()
        con.close()
        self.redirect(f"/admin/time?month={quote_plus(month)}&msg=" + quote_plus("Zeiteintrag gespeichert. Die Stunden wurden neu berechnet."))

    def handle_delete_time_entry(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        entry_id = self.form_value(form, "id").strip()
        month = self.form_value(form, "month", current_month()).strip()
        if not re.match(r"^\d{4}-\d{2}$", month):
            month = current_month()
        if not entry_id.isdigit():
            return self.redirect(f"/admin/time?month={quote_plus(month)}&error=" + quote_plus("Ungültiger Zeiteintrag."))
        con = db()
        cur = con.execute("DELETE FROM time_entries WHERE id=?", (entry_id,))
        con.commit()
        deleted = cur.rowcount
        con.close()
        if deleted:
            return self.redirect(f"/admin/time?month={quote_plus(month)}&msg=" + quote_plus("Zeiteintrag gelöscht."))
        return self.redirect(f"/admin/time?month={quote_plus(month)}&error=" + quote_plus("Zeiteintrag wurde nicht gefunden."))

    def handle_order(self):
        """Interne Bestellung eines Standorts (AP05).

        Reihenfolge – jede Stufe ist serverseitig, ein gesperrter Knopf im Browser ersetzt nichts davon:
        1. Vorgangsnummer schon verbraucht?  -> die vorhandene Bestellung zeigen, nichts neu anlegen
        2. Wer bestellt?  persönliche PIN (Übergang: Name, solange noch keine PIN vergeben ist)
        3. Positionen lesen (nur Produkte dieses Standorts)
        4. Heute schon bestellt?  -> ausdrückliche Bestätigung verlangen
        5. Gleicher Warenkorb vor wenigen Sekunden?  -> als Doppelsendung erkennen
        6. Anlegen in EINER Transaktion; die Datenbank lässt eine Vorgangsnummer nur einmal zu
        """
        buyer_key = self.current_buyer_key()
        if not buyer_key:
            return self.redirect("/login")
        form = self.read_form()
        location_id = buyer_key
        location_data = find_location(location_id)
        if not location_can_order(location_data):
            return self.redirect("/standort/zeit" if location_can_time(location_data) else "/choose")
        location = location_data["name"] if location_data else ""
        if not location:
            return self.show_order_form("Bitte Standort und Namen des Bestellers ausfüllen.")
        uid = unternehmen_jetzt()
        vorgang_id = self.form_value(form, "vorgang_id").strip().lower()
        note = self.form_value(form, "note").strip()

        # 1. Vorgangsnummer
        con = db()
        try:
            vorhanden = bw.bestellung_zu_vorgang(con, uid, location, vorgang_id)
        finally:
            con.close()
        if vorhanden is not None:
            return self.bestellung_bestaetigung(buyer_key, vorhanden["id"], doppelt=True)

        # 2. Wer bestellt?
        mitarbeiter_id = None
        if bw.pflicht_aktiv() or (bw.pins_lesen() and self.form_value(form, "pin").strip()):
            # Nach Aktivierung der PIN-Pflicht gibt es keinen Weg über eine Namenseingabe (ordered_by wird ignoriert).
            person, fehler, _ = bw.pin_zuordnen(self.form_value(form, "pin"), buyer_key)
            if not person:
                return self.show_order_form(fehler)
            ordered_by, mitarbeiter_id = person["name"], person["id"]
        else:
            ordered_by = self.form_value(form, "ordered_by").strip()
            if not ordered_by:
                return self.show_order_form("Bitte Standort und Namen des Bestellers ausfüllen.")
            mitarbeiter_id = mit.id_zu_name(ordered_by)

        # 3. Positionen
        products = get_products(True, buyer_key=buyer_key)
        con = db()
        items = []
        try:
            for p in products:
                raw = self.form_value(form, f"qty_{p['id']}", "0").strip() or "0"
                try:
                    qty = int(raw)
                except ValueError:
                    qty = 0
                qty = min(qty, MAX_ORDER_QUANTITY)
                if qty > 0:
                    quelle = bw.standard_quelle(con, uid, p)
                    items.append(
                        {
                            "product_id": p["id"],
                            "product_name": p["name"],
                            "package_size": p["package_size"],
                            "category": category_text(product_categories(p)),
                            "source": quelle["name"],
                            "quantity": qty,
                            "lieferant_id": quelle["lieferant_id"],
                            "bezug_id": quelle["bezug_id"],
                            "inhalt_menge": quelle["inhalt_menge"],
                            "inhalt_einheit": quelle["inhalt_einheit"],
                        }
                    )
            if not items:
                return self.show_order_form("Bitte bei mindestens einem Produkt eine Menge eintragen.")

            # 4. Heute schon bestellt? Dann nur mit ausdrücklicher Bestätigung.
            bestaetigt = self.form_value(form, "wiederholung_bestaetigt") == "1"
            schon = bw.heute_bestellt(con, uid, location, produkt_ids=[i["product_id"] for i in items])
            if schon and not bestaetigt:
                return self.zeige_wiederholung_nachfrage(buyer_key, location, items, schon, vorgang_id, note,
                                                         self.form_value(form, "bild_vorab"), form)
            # 5. Gleicher Warenkorb gerade eben (zweites Gerät, Wiederholung nach Abbruch)?
            if not bestaetigt:
                gleich = bw.kuerzlich_gleich(con, uid, location, bw.inhalt_pruefsumme(location, items))
                if gleich is not None:
                    return self.bestellung_bestaetigung(buyer_key, gleich["id"], doppelt=True)
        finally:
            con.close()

        order_image_filename = None
        vorab = self.form_value(form, "bild_vorab").strip()
        if vorab and re.fullmatch(r"[A-Za-z0-9_-]+-[0-9a-f]{10}\.(jpg|jpeg|png|gif|webp|heic|heif)", vorab) \
                and os.path.exists(os.path.join(ORDER_IMAGE_DIR, vorab)):
            order_image_filename = vorab
        for image_field in ["order_image", "order_image_camera", "order_image_gallery"]:
            uploaded_image = form.get(image_field)
            if isinstance(uploaded_image, UploadedFile) and uploaded_image.filename and uploaded_image.content:
                if len(uploaded_image.content) > MAX_ORDER_IMAGE_BYTES:
                    return self.show_order_form("Das Bild zur Bestellung ist zu groß. Bitte maximal 10 MB hochladen.")
                order_image_filename = slug_filename(uploaded_image.filename)
                with open(os.path.join(ORDER_IMAGE_DIR, order_image_filename), "wb") as f:
                    f.write(uploaded_image.content)
                break

        order_number = berlin_now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4].upper()
        created_at = berlin_now().strftime("%d.%m.%Y %H:%M")
        order = {
            "order_number": order_number,
            "location": location,
            "ordered_by": ordered_by,
            "buyer_group": location,
            "note": note,
            "order_image_filename": order_image_filename,
            "created_at": created_at,
        }
        try:
            pdf_filename = create_pdf(order, items)
            with open(os.path.join(ORDER_DIR, pdf_filename), "rb") as f:
                pdf_data = f.read()
        except Exception as exc:
            print(f"PDF-Erstellung fehlgeschlagen: {exc}")
            return self.show_order_form("Die PDF zur Bestellung konnte nicht erstellt werden. Bitte prüfe die Eingaben und versuche es erneut.")
        # Keine Mail pro Bestellung mehr – die Bestellungen kommen gesammelt um 6 Uhr am nächsten Morgen (tagesmail_uhr_starten).
        con = db()
        try:
            order_id, neu = bw.bestellung_anlegen(con, uid, {
                "order_number": order_number, "location": location, "ordered_by": ordered_by,
                "buyer_group": location, "note": note, "pdf_filename": pdf_filename, "pdf_data": pdf_data,
                "order_image_filename": order_image_filename, "vorgang_id": vorgang_id,
                "bewusst_wiederholt": bestaetigt, "mitarbeiter_id": mitarbeiter_id,
            }, items)
        except sqlite3.IntegrityError:
            con.close()
            return self.show_order_form("Diese Bestellung konnte nicht gesendet werden. Bitte die Seite neu laden und noch einmal senden.")
        finally:
            try:
                con.close()
            except Exception:
                pass
        if not neu:
            # Zwei gleichzeitige Sendungen: die andere war schneller. Die überzählige PDF wird entfernt.
            try:
                os.remove(os.path.join(ORDER_DIR, pdf_filename))
            except OSError:
                pass
            return self.bestellung_bestaetigung(buyer_key, order_id, doppelt=True)
        store_pdf_file(pdf_filename, pdf_data)
        try:
            send_order_push(order_number, location, ordered_by, items, note)
        except Exception as exc:
            print(f"Push-Benachrichtigung für Bestellung fehlgeschlagen: {exc}")
        delete_cart_draft(location_id)
        return self.bestellung_bestaetigung(buyer_key, order_id, doppelt=False)

    def bestellung_bestaetigung(self, buyer_key, order_id, doppelt=False):
        """Bestätigungsseite. Wird auch beim Neuladen oder bei einer Wiederholung gezeigt – ohne etwas neu anzulegen."""
        con = db()
        try:
            order = con.execute(
                "SELECT id, order_number, location, ordered_by, buyer_group, note, pdf_filename, order_image_filename, created_at "
                "FROM orders WHERE id=? AND unternehmen_id=?", (order_id, unternehmen_jetzt())).fetchone()
        finally:
            con.close()
        if order is None:
            return self.redirect("/")
        order = dict(order)
        order["base_url"] = self.base_url()
        wa_link = whatsapp_order_link(order)
        whatsapp_button = f'<a class="button" target="_blank" rel="noopener" href="{esc(wa_link)}">Per WhatsApp senden</a>' if wa_link else ''
        cart_cleanup_script = f"""
        <script>
        (function () {{
          var locationKey = {json.dumps(buyer_key)};
          try {{
            window.localStorage.removeItem('opaPetersCart:' + locationKey);
            window.localStorage.removeItem('opaPetersCartBackup:' + locationKey);
          }} catch (error) {{}}
          try {{
            var xhr = new XMLHttpRequest();
            xhr.open('POST', '/cart-draft', true);
            xhr.setRequestHeader('Content-Type', 'application/json; charset=utf-8');
            xhr.send(JSON.stringify({{ action: 'clear' }}));
          }} catch (error) {{}}
        }})();
        </script>
        """
        hinweis = ("<p><b>Diese Bestellung war schon gesendet.</b> Es wurde nichts doppelt angelegt.</p>" if doppelt else "")
        body = f"""
        <section class="box narrow success">
            <h2>Bestellung gesendet</h2>
            {hinweis}
            <p>Die Bestellung <strong>{esc(order['order_number'])}</strong> von {esc(order['ordered_by'])} wurde erstellt.</p>
            <p>Deine Bestellung wurde erfolgreich übermittelt. Vielen Dank.</p>
            {f'<p>Das Bild zur Bestellung wurde mitgespeichert.</p>' if order['order_image_filename'] else ''}
            <p>Die PDF wurde erstellt und kann direkt geöffnet oder gedruckt werden.</p>
            <p><a class="button" href="/">Neue Bestellung erfassen</a> <a class="button primary" href="{esc(pdf_viewer_href(order['pdf_filename']))}">PDF öffnen / drucken</a> {whatsapp_button}</p>
        </section>{cart_cleanup_script}"""
        self.send_html(page("Bestellung gesendet", body, buyer_key=buyer_key))

    def zeige_wiederholung_nachfrage(self, buyer_key, location, items, schon, vorgang_id, note, bild_vorab, form):
        """Heute wurde etwas davon schon bestellt: ausdrücklich bestätigen lassen (serverseitig durchgesetzt)."""
        zeilen = "".join(
            f'<tr class="heute-bestellt"><td><b>{esc(i["product_name"])}</b><small class="vw-klein-block">{esc(i["package_size"])}</small></td>'
            f'<td class="zahl">{i["quantity"]}</td>'
            f'<td>{esc(bw.markierung_text(schon[i["product_id"]])) if i["product_id"] in schon else "–"}</td></tr>'
            for i in items
        )
        versteckt = "".join(f'<input type="hidden" name="qty_{i["product_id"]}" value="{i["quantity"]}">' for i in items)
        bild_vorab = (bild_vorab or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+-[0-9a-f]{10}\.(jpg|jpeg|png|gif|webp|heic|heif)", bild_vorab):
            bild_vorab = ""
        for image_field in ["order_image", "order_image_camera", "order_image_gallery"]:
            uploaded_image = form.get(image_field)
            if isinstance(uploaded_image, UploadedFile) and uploaded_image.filename and uploaded_image.content \
                    and len(uploaded_image.content) <= MAX_ORDER_IMAGE_BYTES:
                bild_vorab = slug_filename(uploaded_image.filename)
                with open(os.path.join(ORDER_IMAGE_DIR, bild_vorab), "wb") as f:
                    f.write(uploaded_image.content)
                break
        if bw.pflicht_aktiv():
            wer_feld = ('<label>Deine PIN zur Bestätigung *<input name="pin" type="password" inputmode="numeric" pattern="[0-9]*" '
                        'minlength="4" maxlength="6" autocomplete="off" required class="pin-eingabe"></label>')
        else:
            wer_feld = f'<input type="hidden" name="ordered_by" value="{esc(self.form_value(form, "ordered_by"))}">'
        body = f"""
        <section class="box narrow wiederholung">
            <h2>Heute schon bestellt</h2>
            <p>Für <b>{esc(location)}</b> wurde heute schon etwas davon bestellt. Willst du es <b>bewusst noch einmal</b> bestellen?</p>
            <div class="vw-tabelle-wrap"><table class="vw-tabelle"><tr><th>Produkt</th><th class="zahl">jetzt</th><th>heute schon</th></tr>{zeilen}</table></div>
            <form method="post" action="/order" class="wiederholung-form">
                {versteckt}
                <input type="hidden" name="vorgang_id" value="{esc(vorgang_id)}">
                <input type="hidden" name="note" value="{esc(note)}">
                <input type="hidden" name="bild_vorab" value="{esc(bild_vorab)}">
                <input type="hidden" name="wiederholung_bestaetigt" value="1">
                {wer_feld}
                <div class="cart-actions">
                    <a class="button" href="/">Nein, zurück zur Bestellung</a>
                    <button class="button-yellow" type="submit">Ja, bewusst nochmals bestellen</button>
                </div>
            </form>
        </section>"""
        self.send_html(page("Heute schon bestellt", body, buyer_key=buyer_key))


    # ------------------------------------------------------------------
    # Kundenbestellungen aus dem Webshop
    # ------------------------------------------------------------------

    def show_kundenbestellungen(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        darf_bearbeiten = self.darf("kundenauftraege.verwalten")
        body = kb.STIL + kb.seite_liste(
            lambda name: self.query_text(query, name),
            hinweise=vau.auftragshinweise() if darf_bearbeiten else "",
            werkzeuge=vau.auftragswerkzeuge() if darf_bearbeiten else "",
            aktionen='<a class="button" href="/admin/kundenbestellungen/abgleich">Bestellungen abgleichen</a>' if darf_bearbeiten else "",
        )
        return self.admin_seite("Bestellungen und Reservierungen", body)

    def show_kundenbestellungen_kalender(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        darf_bearbeiten = self.darf("kundenauftraege.verwalten")
        body = kb.STIL + kb.seite_kalender(
            lambda name: self.query_text(query, name),
            hinweise=vau.auftragshinweise() if darf_bearbeiten else "",
            werkzeuge=vau.auftragswerkzeuge() if darf_bearbeiten else "",
        )
        return self.admin_seite("Terminkalender", body)

    def show_kundenbestellung(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        query = query or {}
        try:
            bestell_id = int(self.query_text(query, "id") or 0)
        except ValueError:
            bestell_id = 0
        inhalt = kb.seite_detail(bestell_id, lambda name: self.query_text(query, name))
        if inhalt is None:
            return self.redirect("/admin/kundenbestellungen?error=" + quote_plus("Diesen Vorgang gibt es nicht."))
        eintrag = kb.details(bestell_id)
        zusatz = vau.akte_zusatz(self, bestell_id, query) if self.darf("kundenauftraege.verwalten") else ""
        return self.admin_seite(kb.quelle_art(eintrag.get("quelle") if eintrag else None), kb.STIL + inhalt + zusatz)

    def handle_webshop_bestellung(self, nur_puffern=False):
        """Nimmt eine Bestellung von opapeters.de entgegen.

        Kann die Bestellung gerade nicht gespeichert werden, wird die geprüfte
        Sendung dauerhaft zwischengespeichert (Bestellabgleich) und später
        verarbeitet. Die Webseite bekommt trotzdem einen Fehler und wiederholt –
        doppelt entsteht dadurch nichts."""
        laenge = int(self.headers.get("Content-Length", 0) or 0)
        if laenge <= 0 or laenge > 8 * 1024 * 1024:      # bisher 512 KB: größere Bestellbestätigungen wurden dauerhaft abgewiesen
            return self.send_json({"ok": False, "error": "Keine oder zu grosse Daten."}, 400)
        rohdaten = self.rfile.read(laenge)
        signatur = self.headers.get("X-OP-Signatur", "")
        if not kb.signatur_pruefen(rohdaten, signatur):
            return self.send_json({"ok": False, "error": "Signatur stimmt nicht."}, 401)
        try:
            daten = json.loads(rohdaten.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            return self.send_json({"ok": False, "error": "Daten sind kein gueltiges JSON."}, 400)
        if not isinstance(daten, dict):
            return self.send_json({"ok": False, "error": "Daten haben ein unerwartetes Format."}, 400)
        try:
            if nur_puffern:
                raise TimeoutError("Schreibsperre belegt")
            erfolg, meldung, bestell_id, _neu = webshop_verarbeiten(daten, "direkt")
        except Exception as fehler:
            # z. B. Datenbank gesperrt oder voll: nichts verlieren
            try:
                abg.puffern(rohdaten, signatur)
                print("Webshop-Eingang: zwischengespeichert (" + type(fehler).__name__ + ")", flush=True)
            except Exception as fehler2:
                print("Webshop-Eingang: Zwischenspeichern NICHT möglich:", type(fehler2).__name__, flush=True)
            return self.send_json({"ok": False, "error": "Vorübergehend nicht gespeichert, bitte wiederholen.", "zwischengespeichert": True}, 503)
        if not erfolg:
            return self.send_json({"ok": False, "error": meldung}, 400)
        return self.send_json({"ok": True, "meldung": meldung, "id": bestell_id})

    def show_bestellabgleich(self, query=None):
        if not self.is_admin():
            return self.redirect("/admin/login")
        if not self.darf("kundenauftraege.verwalten"):
            raise PermissionError("Für den Bestellabgleich fehlt die Berechtigung „Kundenaufträge verwalten“.")
        query = query or {}
        body = kb.STIL + vabg.seite(lambda name: self.query_text(query, name), admin_kopf, admin_meldungen)
        return self.admin_seite("Bestellungen abgleichen", body)

    def handle_bestellabgleich(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        if not self.darf("kundenauftraege.verwalten"):
            raise PermissionError("Für den Bestellabgleich fehlt die Berechtigung „Kundenaufträge verwalten“.")
        form = self.read_form()
        ziel = "/admin/kundenbestellungen/abgleich?"
        try:
            ok, ergebnis = vabg.starten(lambda name: self.form_value(form, name), self.ap02_wer())
        except sqlite3.OperationalError:
            return self.redirect(ziel + "error=" + quote_plus("Die Datenbank ist gerade beschäftigt. Bitte in einer Minute erneut versuchen."))
        if ok:
            sich.protokollieren(self.ap02_wer(), "kundenauftraege", "bestellabgleich", "Bestellabgleich gestartet",
                                nachher=f"Lauf {ergebnis}")
            return self.redirect(ziel + "lauf=" + quote_plus(str(ergebnis)))
        return self.redirect(ziel + "error=" + quote_plus(str(ergebnis)))

    def handle_kundenbestellung_status(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        rueck = "&rueck=" + quote_plus(self.form_value(form, "rueck")[:2048])
        bestell_id = self.form_value(form, "id")
        neuer_status = self.form_value(form, "status")
        if kb.status_setzen(bestell_id, neuer_status):
            ziel = f"/admin/kundenbestellung?id={quote_plus(str(bestell_id))}{rueck}&msg=" + quote_plus("Stand geaendert.")
        else:
            ziel = f"/admin/kundenbestellung?id={quote_plus(str(bestell_id))}{rueck}&error=" + quote_plus("Dieser Stand ist nicht vorgesehen.")
        return self.redirect(ziel)

    def handle_kundenbestellung_notiz(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        rueck = "&rueck=" + quote_plus(self.form_value(form, "rueck")[:2048])
        bestell_id = self.form_value(form, "id")
        kb.notiz_setzen(bestell_id, self.form_value(form, "notiz"))
        return self.redirect(
            f"/admin/kundenbestellung?id={quote_plus(str(bestell_id))}{rueck}&msg=" + quote_plus("Notiz gespeichert.")
        )

    def handle_kundenbestellung_loeschen(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        rueck = "&rueck=" + quote_plus(self.form_value(form, "rueck")[:2048])
        bestell_id = self.form_value(form, "id")
        if self.form_value(form, "sicher") != "ja":
            return self.redirect(
                f"/admin/kundenbestellung?id={quote_plus(str(bestell_id))}{rueck}&error="
                + quote_plus("Zum Loeschen bitte den Haken setzen.")
            )
        vorher = kb.details(bestell_id) or {}
        nummer = (vorher.get("bestellung") or vorher).get("bestellnummer") or ""
        erfolg, beschreibung = kb.loeschen(bestell_id)
        if erfolg and nummer.startswith("OPS-"):
            try:
                ops.geraete_freigeben(nummer)      # Vitrinen sofort wieder buchbar
            except Exception as fehler:
                print("Onlineshop: Geräte konnten nicht freigegeben werden:", fehler, flush=True)
        if not erfolg:
            return self.redirect(
                "/admin/kundenbestellungen?error=" + quote_plus("Diesen Vorgang gibt es nicht.")
            )
        return self.redirect(
            "/admin/kundenbestellungen?msg=" + quote_plus(f"{beschreibung} wurde geloescht.")
        )

    def handle_kundenbestellung_produktionsauftrag(self):
        if not self.is_admin():
            return self.redirect("/admin/login")
        form = self.read_form()
        rueck = "&rueck=" + quote_plus(self.form_value(form, "rueck")[:2048])
        bestell_id = self.form_value(form, "id")
        eintrag = kb.details(bestell_id)
        if not eintrag:
            return self.redirect("/admin/kundenbestellungen?error=" + quote_plus("Diese Bestellung gibt es nicht."))
        titel = "Auftragsblatt" if eintrag.get("quelle") in ("reservierung", "eistonne") else "Produktionsauftrag"
        dateiname = erzeuge_kunden_produktionsauftrag(eintrag)
        kb.dokument_merken(eintrag["id"], "produktionsauftrag", titel, dateiname)
        return self.redirect(
            f"/admin/kundenbestellung?id={quote_plus(str(bestell_id))}{rueck}&msg=" + quote_plus(titel + " erstellt.")
        )



def datenbank_lebt():
    con = db()
    try:
        return con.execute("SELECT 1").fetchone() is not None
    finally:
        con.close()


def webshop_dokumente_ablegen(bestell_id, daten):
    """Mitgeschickte Unterlagen, etwa die Bestellbestätigung, ablegen (höchstens 5 PDFs bis 4 MB)."""
    unterlagen = daten.get("dokumente")
    if not bestell_id or not isinstance(unterlagen, list):
        return
    for stueck in unterlagen[:5]:
        if not isinstance(stueck, dict):
            continue
        roh = stueck.get("inhalt_base64") or ""
        art = str(stueck.get("art") or "sonstiges").strip() or "sonstiges"
        titel = str(stueck.get("titel") or "Unterlage").strip()
        if not roh or len(roh) > 6 * 1024 * 1024:
            continue
        try:
            pdf = base64.b64decode(roh, validate=True)
        except Exception:
            continue
        if not pdf.startswith(b"%PDF") or len(pdf) > 4 * 1024 * 1024:
            continue
        name = str(stueck.get("dateiname") or f"{art}-{daten.get('bestellnummer')}.pdf")
        name = os.path.basename(name).replace(" ", "-")
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        store_pdf_file(name, pdf)
        kb.dokument_merken(bestell_id, art, titel, name)


def webshop_verarbeiten(daten, wie="direkt"):
    """Ein Weg für alle Bestellungen der Webseite: direkte Übergabe, Eingangspuffer und Bestellabgleich.

    ``wie``: "direkt" (die Webseite schickt), "puffer", "automatisch"/"neustart"/"manuell" (Bestellabgleich).
    Der Bestellabgleich ruft dies für fehlende Vorgänge auf und für Änderungen, die die Webseite noch nicht bestätigt bekommen hat.
    -> (ok, meldung, id, neu)"""
    erfolg, meldung, bestell_id = kb.aufnehmen(daten)
    if not erfolg:
        return False, meldung, None, False
    neu = meldung.startswith("Bestellung aufgenommen")
    webshop_dokumente_ablegen(bestell_id, daten)
    if neu and wie != "direkt":
        try:
            bemerkung = "Nach einem Ausfall automatisch nachgeladen" if wie in ("automatisch", "neustart", "puffer") else "Über „Bestellungen abgleichen“ nachgeladen"
            if daten.get("abgleich_nachgebaut"):
                bemerkung += " – Daten von der Webseite neu zusammengestellt, bitte prüfen"
            aut.verlauf_schreiben(bestell_id, "nachgeladen", "System", "", bemerkung=bemerkung)
        except Exception as fehler:
            print("Bestellabgleich: Verlauf nicht geschrieben:", type(fehler).__name__, flush=True)
    # Nur bei einer wirklich neuen Bestellung aufs Handy melden, nicht bei
    # jeder Aktualisierung. Der Versand laeuft nebenher, damit die Webseite
    # nicht auf die Push-Dienste warten muss. Nachgeladene melden gesammelt.
    if neu and wie in ("direkt", "puffer"):
        threading.Thread(target=send_push_notification, args=(kb.push_nachricht(bestell_id),), daemon=True).start()
    return True, meldung, bestell_id, neu


def bestellabgleich_melden(neue_ids, wie):
    """Eine Sammelmeldung statt vieler einzelner, wenn nach einem Ausfall mehrere Bestellungen nachgeladen wurden."""
    if not neue_ids:
        return
    if len(neue_ids) == 1:
        nachricht = kb.push_nachricht(neue_ids[0])
    else:
        nachricht = {"title": f"{len(neue_ids)} Bestellungen nachgeladen",
                     "body": "Nach einer Unterbrechung von der Webseite übernommen.", "url": "/admin/kundenbestellungen"}
    threading.Thread(target=send_push_notification, args=(nachricht,), daemon=True).start()


def erzeuge_kunden_produktionsauftrag(eintrag):
    """Baut den Produktionsauftrag zu einer Kundenbestellung als PDF."""
    stile = getSampleStyleSheet()
    normal = ParagraphStyle("kb_normal", parent=stile["Normal"], fontSize=9, leading=12)
    klein = ParagraphStyle("kb_klein", parent=normal, fontSize=8, textColor=colors.grey)
    titel = ParagraphStyle("kb_titel", parent=stile["Heading1"], fontSize=18, spaceAfter=2)

    puffer = io.BytesIO()
    dokument = SimpleDocTemplate(
        puffer, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Produktionsauftrag {eintrag['bestellnummer']}",
    )

    inhalt = [Paragraph("Produktionsauftrag", titel)]
    inhalt.append(Paragraph(f"Bestellung {esc(eintrag['bestellnummer'])} · Webshop", klein))
    inhalt.append(Spacer(1, 8 * mm))

    abholung = eintrag.get("abholdatum") or ""
    if abholung:
        try:
            abholung = date.fromisoformat(abholung).strftime("%d.%m.%Y")
        except Exception:
            pass
    if eintrag.get("abholzeit"):
        abholung = f"{abholung} {eintrag['abholzeit']}"

    kopfdaten = [
        ["Abholung", abholung or "ohne Datum"],
        ["Kundschaft", eintrag.get("kunde_name") or "–"],
        ["Telefon", eintrag.get("kunde_telefon") or "–"],
        ["E-Mail", eintrag.get("kunde_email") or "–"],
    ]
    kopf_tabelle = Table([pdf_table_row(z, normal) for z in kopfdaten], colWidths=[35 * mm, 135 * mm])
    kopf_tabelle.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#e5dccd")),
    ]))
    inhalt.append(kopf_tabelle)
    inhalt.append(Spacer(1, 7 * mm))

    zeilen = [["Artikel", "Ausführung", "Menge"]]
    for posten in eintrag["posten"]:
        menge = posten["menge"]
        menge_text = str(int(menge)) if float(menge).is_integer() else str(menge)
        eigener_tag = kb.eigener_tag_text(posten, " – Abholung ")
        zeilen.append([posten["produkt"] + eigener_tag, posten.get("variante") or "–", menge_text])

    posten_tabelle = Table(
        [pdf_table_row(z, normal) for z in zeilen], colWidths=[85 * mm, 55 * mm, 30 * mm], repeatRows=1
    )
    posten_tabelle.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#faf3e9")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#e5dccd")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (2, 1), (2, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    inhalt.append(posten_tabelle)

    if eintrag.get("kundennotiz"):
        inhalt.append(Spacer(1, 6 * mm))
        inhalt.append(Paragraph("<b>Nachricht der Kundschaft</b>", normal))
        inhalt.append(Paragraph(esc(eintrag["kundennotiz"]), normal))

    if eintrag.get("interne_notiz"):
        inhalt.append(Spacer(1, 4 * mm))
        inhalt.append(Paragraph("<b>Interne Notiz</b>", normal))
        inhalt.append(Paragraph(esc(eintrag["interne_notiz"]), normal))

    inhalt.append(Spacer(1, 10 * mm))
    inhalt.append(Paragraph(
        f"Erstellt am {berlin_now().strftime('%d.%m.%Y um %H:%M')} · OPA PETERS", klein
    ))

    dokument.build(inhalt)
    daten = puffer.getvalue()
    puffer.close()

    dateiname = f"produktionsauftrag-webshop-{eintrag['bestellnummer']}.pdf".replace("/", "-").replace(" ", "-")
    store_pdf_file(dateiname, daten)
    return dateiname



def dateirechte_schuetzen():
    """Nur der Dienstbenutzer darf Daten, Einstellungen, Schlüssel und Sicherungen lesen.

    Gilt für alles Neue durch ``umask`` und für alles Vorhandene durch dieses
    Nachziehen bei jedem Start. Aufgeführt sind bewusst nur die empfindlichen
    Dateien; Dokumente und Bilder werden von der Anwendung selbst ausgeliefert.
    Gibt die Pfade zurück, bei denen das Setzen der Rechte nicht gelang.
    """
    misslungen = []
    ordner = [DATA_DIR, os.path.dirname(BH_DB_PATH), os.path.join(DATA_DIR, "sicherungen")]
    dateien = [SETTINGS_PATH, SETTINGS_PATH + ".neu", DB_PATH, BH_DB_PATH,
               DB_PATH + "-wal", DB_PATH + "-shm", BH_DB_PATH + "-wal", BH_DB_PATH + "-shm",
               os.path.join(DATA_DIR, "app_secret"), EINRICHTUNG_PFAD,
               os.path.join(os.path.dirname(BH_DB_PATH), "zugang.key"), per.schluessel_pfad()]
    for pfad in ordner:
        if os.path.isdir(pfad):
            try:
                os.chmod(pfad, 0o700)
            except OSError:
                misslungen.append(pfad)
    for pfad in dateien:
        if os.path.isfile(pfad):
            try:
                os.chmod(pfad, 0o600)
            except OSError:
                misslungen.append(pfad)
    # lose Dateien direkt in sicherungen/ (zum Beispiel Sicherungen vor dem Leeren)
    sich_ordner = os.path.join(DATA_DIR, "sicherungen")
    if os.path.isdir(sich_ordner):
        for wurzel, unterordner, namen in os.walk(sich_ordner):
            for name in unterordner + namen:
                pfad = os.path.join(wurzel, name)
                try:
                    os.chmod(pfad, 0o700 if os.path.isdir(pfad) else 0o600)
                except OSError:
                    misslungen.append(pfad)
    return misslungen


def sicherung_einrichten():
    """Sicherung und Schlüsselquellen einrichten (auch vom Update-Werkzeug genutzt, ohne den Server zu starten)."""
    if getattr(sicherung_einrichten, "_fertig", False):
        return
    sicherung_einrichten._fertig = True
    sic.init(DATA_DIR, {"bestellsystem": DB_PATH, "buchhaltung": BH_DB_PATH},
             schreib_sperre=SCHREIB_SPERRE)
    sic.schluessel_quellen_setzen([
        {"name": "zugang.key", "pfad": os.path.join(os.path.dirname(BH_DB_PATH), "zugang.key"), "beschreibung": "Portal-Zugangsdaten der Buchhaltung",
         "benoetigt": lambda: os.path.isfile(os.path.join(os.path.dirname(BH_DB_PATH), "zugang.key")) or False},
        {"name": "personal.key", "pfad": per.schluessel_pfad(), "beschreibung": "verschlüsselte Stundenlöhne und Gehälter", "benoetigt": per.verguetung_vorhanden},
        {"name": "app_secret", "pfad": os.path.join(DATA_DIR, "app_secret"), "beschreibung": "Sitzungen und PIN-Prüfwerte der Mitarbeiter",
         "benoetigt": lambda: not os.environ.get("APP_SECRET")},
    ])
    # Konfiguration außerhalb des Datenordners (liegt in keiner Datensicherung): Push-Schlüssel und Mailzugang gehören ins getrennte Schlüsselpaket
    for _n, _env, _std, _text in (
        ("push_private.pem", "PUSH_VAPID_PRIVATE_KEY_FILE", "/etc/opa-peters/push_private.pem", "geheimer Push-Schlüssel des Servers"),
        ("push_public.pem", "PUSH_VAPID_PUBLIC_KEY_FILE", "/etc/opa-peters/push_public.pem", "öffentlicher Push-Schlüssel (Geräte sind darauf angemeldet)"),
        ("mail.env", "", "/etc/opa-peters/mail.env", "Mailzugang des Servers (Umgebungsdatei)"),
    ):
        sic.SCHLUESSEL_QUELLEN.append({"name": _n, "pfad": os.environ.get(_env, _std) if _env else _std, "beschreibung": _text,
                                       "benoetigt": lambda: False})
    sic.PERSONAL_LESETEST = per.entschluesseln


def main():
    # AP02: alles, was der Dienst neu anlegt, ist nur für ihn lesbar.
    os.umask(0o077)
    dbk.einrichten(DB_PATH)
    mand.spalten_nachziehen(DB_PATH)   # AP04: Mandantenspalte vor den ersten Abfragen, auch bei Altbeständen
    init_db()
    bh.init(DATA_DIR)
    dbk.einrichten(BH_DB_PATH)
    threading_start = __import__('threading').Thread(target=bh.abgleichen, daemon=True).start()  # nach Updates offene Zahlungen neu bewerten
    bh.nachtlauf_starten(taeglich=bh_monatserinnerung)
    tagesmail_uhr_starten()
    kalk_init()
    inventur_init()
    seed_demo_products()
    haendler_init()
    mand.spalten_nachziehen(DB_PATH)

    # AP02: Zugang, Unternehmen, Sicherung
    sich.init(DB_PATH, APP_SECRET)
    zugs.init(DB_PATH)
    zugs.init_filter()
    vws.init({"esc": esc, "page": page, "admin_kopf": admin_kopf})
    mand.init(DB_PATH, BH_DB_PATH)
    mand.standorte_uebernehmen(location_ids(), mand.STAMM_UNTERNEHMEN)
    stam.init(DB_PATH)                 # AP04: Stammdaten-Struktur und kontrollierte Übernahme des Altbestands
    kalk.init(DB_PATH)                 # AP09: Kalkulation (Unterrezepte, Stände, Auswirkungen)
    kalk.einstellungen_anschluss(load_settings)
    invm.init(DB_PATH)                 # AP09: Spalten und Schreibschutz für festgeschriebene Inventuren
    vst.init({"esc": esc, "page": page, "admin_kopf": admin_kopf, "db": db, "get_locations": get_locations,
              "unternehmen": unternehmen_jetzt, "product_visible_location_keys": product_visible_location_keys,
              "product_has_category": product_has_category, "get_all_categories": get_all_categories,
              "ALL_LOCATIONS_KEY": ALL_LOCATIONS_KEY, "NO_LOCATIONS_KEY": NO_LOCATIONS_KEY})
    bw.init({"geheimnis": APP_SECRET, "normalize_text_key": normalize_text_key, "load_settings": load_settings,
             "save_settings": save_settings, "get_time_employee_names": get_time_employee_names,
             "sich": sich, "unternehmen": unternehmen_jetzt, "mitarbeiter": mit})
    mit.init({"load_settings": load_settings, "save_settings": save_settings, "normalize_text_key": normalize_text_key,
              "unternehmen": unternehmen_jetzt, "sich": sich})
    mit.ids_vergeben(DB_PATH)          # AP05-Nachbesserung: dauerhafte Personenkennung, PINs hängen an der Kennung
    per.init(DB_PATH, DATA_DIR, {"unternehmen": unternehmen_jetzt, "mitarbeiter": mit, "load_settings": load_settings, "save_settings": save_settings,
                                 "normalize_text_key": normalize_text_key, "standort_name": location_label})     # AP11: Stammdaten, Vergütung (verschlüsselt), Abwesenheiten
    zt.init({"mitarbeiter": mit})      # AP11: Zeiterfassung (additive Spalten an time_entries, Pausen, Verlauf)
    prod_abwesenheiten_anschliessen()
    bw.starten(DB_PATH)                # AP05: Spalten und Indizes der internen Bestellungen, Kalendertag für Altbestellungen
    vbw.init({"esc": esc, "page": page, "admin_kopf": admin_kopf, "db": db, "unternehmen": unternehmen_jetzt,
              "get_locations": get_locations, "admin_meldungen": admin_meldungen, "ASSET_VERSION": ASSET_VERSION,
              "STATIC_DIR": STATIC_DIR, "get_time_employees": get_time_employees,
              "normalize_text_key": normalize_text_key, "BESTELL_REITER": BESTELL_REITER, "sich": sich, "mitarbeiter": mit})
    ops.init(DB_PATH, APP_SECRET, UPLOAD_DIR, kb)      # AP06: Tabellen des öffentlichen Shops (additiv)
    vos.init({"esc": esc, "admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "db": db, "unternehmen": unternehmen_jetzt,
              "get_locations": get_locations, "ASSET_VERSION": ASSET_VERSION, "sich": sich})
    aut.init(DB_PATH, kb, {"unternehmen": unternehmen_jetzt, "get_locations": get_locations, "pin_zuordnen": bw.pin_zuordnen, "onlineshop": ops})
    prod.init(DB_PATH, {"unternehmen": unternehmen_jetzt, "pin_zuordnen": bw.pin_zuordnen, "onlineshop": ops,
                        "alt_jobs": alt_produktionsjobs_fuer_uebernahme, "manuelle_arten": produktion_manuelle_arten}, aut)     # AP08: Produktionsplanung (hängt sich in die Warteschlange der Aufträge)
    vpr.init({"esc": esc, "admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "get_locations": get_locations, "sich": sich})
    mab.init(DB_PATH, os.path.join(DATA_DIR, "ablage"), {"unternehmen": unternehmen_jetzt,
                                                          "protokoll": lambda wer, bereich, objekt, was, vorher, nachher, uid:
                                                          sich.protokollieren(wer, bereich, objekt, was, vorher, nachher, unternehmen_id=uid)})
    vmk.init({"admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "unternehmen": unternehmen_jetzt,
              "an_lesen": mail_empfaenger_lesen, "an_speichern": mail_empfaenger_speichern, "email_ok": email_sieht_gueltig_aus,
              "server_absender": lambda: (os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER") or "") if smtp_is_configured() else ""})
    rg.init(DB_PATH, {"artikel_anlegen": ap09_artikel_anlegen})        # AP09: Rechnungen (nutzt die gemeinsame Dokumentablage)
    vap10.init({"esc": esc, "admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "firma": lambda: "OPA PETERS"})
    vap11.init({"esc": esc, "admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "get_locations": get_locations, "standort_name": location_label,
                "geheimnis": APP_SECRET, "pin_zuordnen": bw.pin_zuordnen, "mitarbeiter": mit,
                "pins": bw, "sich": sich, "unternehmen": unternehmen_jetzt, "wer": lambda h: h.ap02_wer()})
    bn.init(DB_PATH, DATA_DIR, {"unternehmen_setzen": unternehmen_setzen_kontext, "aufgaben_offen": aut.aufgaben_offen, "unternehmen_liste": lambda: [u["id"] for u in mand.liste()],
                                "benutzer": sich.benutzer, "rechte_von": rechte_mit_standort, "push_konfig": push_konfig, "sicherung_status": lambda: sic.status(),
                                "gebremst": sich.gebremst})        # AP12: Benachrichtigungszentrale (additive Tabellen bn_*)
    sg.init(DB_PATH, BH_DB_PATH, {"unternehmen_setzen": unternehmen_setzen_kontext, "unternehmen_liste": lambda: [u["id"] for u in mand.liste()], "standort_name": location_label,
                                  "buchhaltung_erlaubt": lambda uid: vap10.bga.mandant_passt(uid)})        # AP12: globale Suche (Index in such_*)
    vsys.init({"admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "BASIS": BASE_DIR, "DATEN": DATA_DIR, "TEST_MODUS": TEST_MODUS,
               "protokoll": lambda wer, bereich, objekt, was: sich.protokollieren(wer, bereich, objekt, was)})
    vap12.init({"admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "push_konfig": push_konfig, "ASSET_VERSION": ASSET_VERSION, "quote": quote_plus,
                "protokoll": sich.protokollieren})
    vap.init({"esc": esc, "admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "get_locations": get_locations, "sich": sich,
              "ASSET_VERSION": ASSET_VERSION, "postfach": vau.postfach_aus_konfiguration,
              "db": db, "unternehmen": unternehmen_jetzt})
    vau.init({"esc": esc, "admin_kopf": admin_kopf, "admin_meldungen": admin_meldungen, "get_locations": get_locations,
              "postfach": vau.postfach_aus_konfiguration})
    sho.init({"esc": esc, "unternehmen": unternehmen_jetzt, "get_locations": get_locations, "ASSET_VERSION": ASSET_VERSION,
              "log": lambda text: print(text, flush=True)})
    ops.wiederholer_starten()                           # AP06: Aufträge, die noch nicht übergeben sind, werden automatisch erneut versucht
    abg.init(DB_PATH, DATA_DIR, kb, {"verarbeiten": webshop_verarbeiten, "unternehmen_kontext": unternehmen_setzen_kontext,
                                     "stamm": lambda: mand.STAMM_UNTERNEHMEN, "melden": bestellabgleich_melden})
    abg.automatik_starten()
    ops.eri.automatik_starten(ops._db, unternehmen_setzen_kontext, abholerinnerung_senden, lambda: not TEST_MODUS and versand_bereit("abholerinnerung"))
    ress.init(DATA_DIR, {"melden": lambda titel, text: threading.Thread(
        target=send_push_notification, args=({"title": titel, "body": text, "url": "/admin/system"},), daemon=True).start()})
    ress.waechter_starten()                             # Serverwächter: RAM, Swap, Platte, Last, Programmspeicher – jede Minute, Protokoll ohne Kundendaten                             # Bestellabgleich: nach Neustart und alle 15 Minuten fehlende Bestellungen von der Webseite holen
    aut.hintergrund_starten()                           # AP07: Gerätenacharbeit und Produktionsabgleiche werden automatisch wiederholt
    mab.automatik_starten(vau.postfach_aus_konfiguration,  # zugeordnete Postfächer alle 15 Minuten abrufen (OP_MAIL_ABRUF_MINUTEN)
                          lambda uid: setattr(_ANFRAGE, "unternehmen_id", int(uid or mand.STAMM_UNTERNEHMEN)),
                          vap.rechnungen_aus_mails)
    bn.starten()                                        # AP12: Meldungen abgleichen, Push planen und senden (wiederholt sich, blockiert nie)
    sg.starten(os.environ.get("SUCHE_INTERVALL"))        # AP12: Suchindex nachführen
    umgestellt = standort_passwoerter_hashen()
    if umgestellt:
        print(f"{umgestellt} Standort-Passwort/-Passwörter auf gehashte Speicherung umgestellt.")
    sich.sitzungen_aufraeumen()
    sicherung_einrichten()
    sic.nachtlauf_starten()
    nicht_geschuetzt = dateirechte_schuetzen()
    if nicht_geschuetzt:
        print("ACHTUNG: Rechte konnten nicht gesetzt werden für: " + ", ".join(nicht_geschuetzt[:5]))

    schluessel = einrichtungsschluessel_erzeugen()
    if schluessel:
        print("")
        print("  Es ist noch kein Zugang eingerichtet.")
        print(f"  Einrichtungsschlüssel: {schluessel}")
        print(f"  (steht auch in {EINRICHTUNG_PFAD})")
        print("  Damit unter /admin/ersteinrichtung das erste Konto anlegen.")
        print("")
    if notzugang_problem():
        print(f"ACHTUNG: {notzugang_hinweis()}")
    if not OEFFENTLICHE_ADRESSE:
        print("ACHTUNG: PUBLIC_BASE_URL ist nicht (gültig) gesetzt – die Herkunftsprüfung "
              "gegen fremde Formulare ist ausgeschaltet, es gilt nur das Sicherheitsmerkmal.")
    else:
        print(f"Öffentliche Adresse: {OEFFENTLICHE_ADRESSE}")

    zustand = sic.status()
    if zustand["verschluesselung_problem"]:
        print(f"ACHTUNG Sicherung: {zustand['verschluesselung_problem']}")
    elif zustand["warnung"]:
        print(f"Datensicherung: {zustand['warnung']}")
    if zustand["extern_status"] == "fehlgeschlagen":
        print(f"ACHTUNG externe Sicherung: {zustand['extern_warnung']}")
    elif zustand["extern_status"] == "nicht_eingerichtet":
        print("Externe Sicherung: noch nicht eingerichtet (offen).")
    offen, _ = mand.offene_abfragen()
    if offen:
        print(f"Mandantentrennung: {offen} Abfragen filtern noch nicht nach Unternehmen (AP03-AP11).")

    print(f"Internes Bestellsystem läuft auf http://localhost:{PORT}")
    if sich.benutzer_anzahl():
        print("Anmeldung mit persönlichem Konto."
              + (" Notfallzugang ist eingerichtet." if notzugang_eingerichtet()
                 else " Kein Notfallzugang eingerichtet."))
    elif notzugang_eingerichtet():
        print("Noch kein persönliches Konto. Anmeldung über den Notfallzugang,"
              " dort nur Konten und Datensicherung.")
    print("Standort-Zugänge werden im Adminbereich unter Standorte gepflegt.")
    # Parallele Anfragen: eine langsame Abfrage hält die anderen Nutzer nicht
    # mehr auf. Jede Anfrage bekommt ihre eigene Datenbankverbindung.
    # Warteschlange für neue Verbindungen: der Standardwert von fünf lässt bei
    # vielen gleichzeitigen Anfragen Verbindungen zurücksetzen (im Lasttest
    # beobachtet). Mehr Platz kostet nichts.
    ThreadingHTTPServer.request_queue_size = 128
    ThreadingHTTPServer((HOST, PORT), App).serve_forever()


if __name__ == "__main__":
    main()

